import io
import logging
import re
import zipfile

from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from . import config as cfg
from .gauth import get_credentials

log = logging.getLogger("drive")
FOLDER_MIME = "application/vnd.google-apps.folder"


def _svc():
    return build("drive", "v3", credentials=get_credentials(), cache_discovery=False)


def folder_url(folder_id):
    return f"https://drive.google.com/drive/folders/{folder_id}"


def file_url(file_id):
    return f"https://drive.google.com/file/d/{file_id}/view"


def extract_folder_id(link: str):
    m = re.search(r"/folders/([A-Za-z0-9_-]+)", link or "")
    return m.group(1) if m else None


def _esc(name):
    return name.replace("\\", "\\\\").replace("'", "\\'")


def _make_public(file_id):
    try:
        _svc().permissions().create(
            fileId=file_id, body={"type": "anyone", "role": "reader"}, supportsAllDrives=True
        ).execute()
    except Exception as e:
        log.warning("Could not set public link on %s: %s (Workspace admin may block link sharing)", file_id, e)


def find_folder(name, parent=None):
    parent = parent or cfg.DRIVE_ROOT_FOLDER_ID
    q = f"name='{_esc(name)}' and mimeType='{FOLDER_MIME}' and '{parent}' in parents and trashed=false"
    r = _svc().files().list(q=q, fields="files(id)", supportsAllDrives=True,
                            includeItemsFromAllDrives=True).execute()
    f = r.get("files", [])
    return f[0]["id"] if f else None


def get_or_create_folder(name):
    fid = find_folder(name)
    if fid:
        return fid
    meta = {"name": name, "mimeType": FOLDER_MIME, "parents": [cfg.DRIVE_ROOT_FOLDER_ID]}
    fid = _svc().files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]
    _make_public(fid)
    return fid


def upload_bytes(folder_id, name, data: bytes, mime: str):
    media = MediaIoBaseUpload(io.BytesIO(data), mimetype=mime or "application/octet-stream", resumable=False)
    f = _svc().files().create(body={"name": name, "parents": [folder_id]}, media_body=media,
                              fields="id", supportsAllDrives=True).execute()
    return f["id"]


def list_files(folder_id, exclude_name=None):
    q = f"'{folder_id}' in parents and trashed=false and mimeType!='{FOLDER_MIME}'"
    r = _svc().files().list(q=q, fields="files(id,name,mimeType)", pageSize=1000,
                            supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
    return [f for f in r.get("files", []) if f["name"] != exclude_name
            and not f["mimeType"].startswith("application/vnd.google-apps")]


def make_zip(folder_id, zip_name):
    """Zips every file in the folder into <zip_name> inside the same folder. Returns the ZIP link."""
    svc = _svc()
    files = list_files(folder_id, exclude_name=zip_name)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            dl = io.BytesIO()
            req = svc.files().get_media(fileId=f["id"], supportsAllDrives=True)
            d = MediaIoBaseDownload(dl, req)
            done = False
            while not done:
                _, done = d.next_chunk()
            z.writestr(f["name"], dl.getvalue())
    buf.seek(0)
    media = MediaIoBaseUpload(buf, mimetype="application/zip", resumable=False)
    q = f"name='{_esc(zip_name)}' and '{folder_id}' in parents and trashed=false"
    ex = svc.files().list(q=q, fields="files(id)", supportsAllDrives=True,
                          includeItemsFromAllDrives=True).execute().get("files", [])
    if ex:
        zid = ex[0]["id"]
        svc.files().update(fileId=zid, media_body=media, supportsAllDrives=True).execute()
    else:
        zid = svc.files().create(body={"name": zip_name, "parents": [folder_id]}, media_body=media,
                                 fields="id", supportsAllDrives=True).execute()["id"]
        _make_public(zid)
    return file_url(zid)

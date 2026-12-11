import io
import logging
import re
from typing import Any

from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.services.gauth import get_drive_service

logger = logging.getLogger(__name__)
MAX_CV_DOWNLOAD_BYTES = 15 * 1024 * 1024
FOLDER_MIME = "application/vnd.google-apps.folder"
EXCLUDED_GOOGLE_MIMES = {
    FOLDER_MIME,
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.google-apps.presentation",
    "application/vnd.google-apps.form",
    "application/vnd.google-apps.shortcut",
}


def extract_folder_id(folder_url_or_id: str | None) -> str | None:
    if not folder_url_or_id:
        return None
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", folder_url_or_id)
    if match:
        return match.group(1)
    if "/" not in folder_url_or_id and len(folder_url_or_id) >= 10:
        return folder_url_or_id.strip()
    return None


def extract_drive_file_id(file_url_or_id: str | None) -> str | None:
    if not file_url_or_id:
        return None
    value = file_url_or_id.strip()
    match = re.search(
        r"/(?:file|document|presentation|spreadsheets)/d/([a-zA-Z0-9_-]+)",
        value,
    )
    if match:
        return match.group(1)
    match = re.search(r"[?&]id=([a-zA-Z0-9_-]+)", value)
    if match:
        return match.group(1)
    if "/" not in value and len(value) >= 10:
        return value
    return None


def infer_doc_type(file_name: str) -> str:
    lower = (file_name or "").lower()
    if "cv" in lower or "resume" in lower:
        return "cv"
    if "cnic" in lower or "id_card" in lower or "nic" in lower:
        return "cnic"
    if "passport" in lower:
        return "passport"
    if "photo" in lower or "pic" in lower or lower.endswith((".jpg", ".jpeg", ".png")):
        return "photo"
    return "other"


def list_folder_files(
    folder_url_or_id: str | None,
    *,
    raise_errors: bool = False,
    exclude_zips: bool = True,
) -> list[dict[str, Any]]:
    """List non-trashed candidate document files inside a Google Drive folder."""
    folder_id = extract_folder_id(folder_url_or_id)
    service = get_drive_service()
    if not service or not folder_id:
        return []

    try:
        resp = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed = false",
                fields="files(id, name, mimeType, webViewLink)",
                pageSize=1000,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        items = resp.get("files", [])
        filtered: list[dict[str, Any]] = []
        for item in items:
            mime_type = str(item.get("mimeType") or "")
            name = str(item.get("name") or "")
            if mime_type in EXCLUDED_GOOGLE_MIMES:
                continue
            if exclude_zips and name.lower().endswith(".zip"):
                continue
            filtered.append(item)
        return filtered
    except Exception as exc:
        logger.warning("Drive list failed for folder %s: %s", folder_id, exc)
        if raise_errors:
            raise
        return []


def list_subfolders(
    folder_url_or_id: str | None,
    *,
    raise_errors: bool = False,
) -> list[dict[str, Any]]:
    """List non-trashed subfolders inside a root Google Drive folder."""
    folder_id = extract_folder_id(folder_url_or_id)
    service = get_drive_service()
    if not service or not folder_id:
        return []

    try:
        resp = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and mimeType = '{FOLDER_MIME}' and trashed = false",
                fields="files(id, name, webViewLink)",
                pageSize=1000,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        return resp.get("files", [])
    except Exception as exc:
        logger.warning("Drive subfolder list failed for folder %s: %s", folder_id, exc)
        if raise_errors:
            raise
        return []


def get_drive_file_metadata(drive_file_id: str) -> dict[str, Any] | None:
    service = get_drive_service()
    if not service or not drive_file_id:
        return None
    try:
        return (
            service.files()
            .get(
                fileId=drive_file_id,
                fields="id,name,mimeType,webViewLink,trashed",
                supportsAllDrives=True,
            )
            .execute()
        )
    except Exception as exc:
        logger.warning("Drive metadata lookup failed for %s: %s", drive_file_id, exc)
        return None


def upload_file_to_drive(
    folder_url_or_id: str | None,
    file_name: str,
    content: bytes,
    mime_type: str = "application/octet-stream",
) -> str | None:
    """Optional background/direct mirror of portal-uploaded file into candidate's Drive folder."""
    folder_id = extract_folder_id(folder_url_or_id)
    service = get_drive_service()
    if not service or not folder_id:
        return None

    try:
        media = MediaIoBaseUpload(io.BytesIO(content), mimetype=mime_type, resumable=False)
        created = (
            service.files()
            .create(
                body={"name": file_name, "parents": [folder_id]},
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        return created.get("id")
    except Exception as exc:
        logger.warning("Drive upload mirror failed for %s: %s", file_name, exc)
        return None


def download_file_from_drive(drive_file_id: str) -> bytes | None:
    service = get_drive_service()
    if not service or not drive_file_id:
        return None
    try:
        metadata = (
            service.files()
            .get(
                fileId=drive_file_id,
                fields="mimeType",
                supportsAllDrives=True,
            )
            .execute()
        )
        mime_type = metadata.get("mimeType", "")
        if mime_type == "application/vnd.google-apps.document":
            content = service.files().export(
                fileId=drive_file_id,
                mimeType="application/pdf",
            ).execute()
            if len(content) > MAX_CV_DOWNLOAD_BYTES:
                logger.warning("Drive CV %s exceeds the download size limit", drive_file_id)
                return None
            return content

        request = service.files().get_media(
            fileId=drive_file_id,
            supportsAllDrives=True,
        )
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
            if buffer.tell() > MAX_CV_DOWNLOAD_BYTES:
                logger.warning("Drive CV %s exceeds the download size limit", drive_file_id)
                return None
        return buffer.getvalue()
    except Exception as exc:
        logger.warning("Drive download failed for %s: %s", drive_file_id, exc)
        return None
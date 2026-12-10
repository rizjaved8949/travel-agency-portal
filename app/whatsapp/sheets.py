import re
import threading
from datetime import datetime

from googleapiclient.discovery import build

from . import config as cfg
from .gauth import get_credentials

HEADERS = [
    "Sr No", "Name", "Father Name", "DoB", "Age", "ID Card Number", "Passport Number",
    "Gulf/Foreign Experience", "Pakistan Experience", "Degree", "Position", "Contact Number",
    "Email", "Drive Folder Link", "ZIP Link", "Status", "Company", "Job ID", "Country",
    "Docs Count", "Last Updated",
]
KEYS = [
    "sr_no", "name", "father_name", "dob", "age", "cnic", "passport", "gulf_exp", "pk_exp",
    "degree", "position", "contact", "email", "folder_link", "zip_link", "status", "company",
    "job_id", "country", "docs_count", "updated",
]
IDX = {k: i for i, k in enumerate(KEYS)}
LAST_COL = chr(64 + len(HEADERS))
JOB_HEADERS = ["Job ID", "Company", "Position", "Country", "Active"]
FAQ_HEADERS = ["Question", "Answer"]

_lock = threading.Lock()


def _svc():
    return build("sheets", "v4", credentials=get_credentials(), cache_discovery=False).spreadsheets()


def _q(tab):
    return "'" + tab.replace("'", "''") + "'"


def _digits(v):
    return re.sub(r"\D", "", str(v or ""))


def _alnum(v):
    return re.sub(r"[^A-Za-z0-9]", "", str(v or "")).upper()


def _ensure_header(s, tab, headers):
    r = s.values().get(spreadsheetId=cfg.SHEET_ID, range=f"{_q(tab)}!1:1").execute()
    if not r.get("values"):
        s.values().update(spreadsheetId=cfg.SHEET_ID, range=f"{_q(tab)}!A1",
                          valueInputOption="RAW", body={"values": [headers]}).execute()


def ensure_tabs():
    s = _svc()
    meta = s.get(spreadsheetId=cfg.SHEET_ID).execute()
    existing = {x["properties"]["title"] for x in meta["sheets"]}
    wanted = [cfg.TAB_CANDIDATES, cfg.TAB_JOBS, cfg.TAB_FAQ]
    reqs = [{"addSheet": {"properties": {"title": t}}} for t in wanted if t not in existing]
    if reqs:
        s.batchUpdate(spreadsheetId=cfg.SHEET_ID, body={"requests": reqs}).execute()
    _ensure_header(s, cfg.TAB_CANDIDATES, HEADERS)
    _ensure_header(s, cfg.TAB_JOBS, JOB_HEADERS)
    _ensure_header(s, cfg.TAB_FAQ, FAQ_HEADERS)


def get_jobs():
    s = _svc()
    vals = s.values().get(spreadsheetId=cfg.SHEET_ID, range=f"{_q(cfg.TAB_JOBS)}!A2:E").execute().get("values", [])
    jobs = []
    for r in vals:
        r = r + [""] * (5 - len(r))
        if not r[2].strip():
            continue
        if r[4].strip().lower() in ("no", "n", "false", "0", "inactive", "closed"):
            continue
        jobs.append({"job_id": r[0].strip(), "company": r[1].strip(),
                     "position": r[2].strip(), "country": r[3].strip()})
    return jobs


def get_faq_rows():
    s = _svc()
    vals = s.values().get(spreadsheetId=cfg.SHEET_ID, range=f"{_q(cfg.TAB_FAQ)}!A2:B").execute().get("values", [])
    return [(r[0], r[1]) for r in vals if len(r) >= 2 and r[0].strip() and r[1].strip()]


def upsert_candidate(data: dict) -> dict:
    """Insert or update by CNIC (then passport). Empty values never overwrite existing ones."""
    with _lock:
        s = _svc()
        rng = f"{_q(cfg.TAB_CANDIDATES)}!A2:{LAST_COL}"
        vals = s.values().get(spreadsheetId=cfg.SHEET_ID, range=rng).execute().get("values", [])
        n = len(HEADERS)
        cnic, pp = _digits(data.get("cnic")), _alnum(data.get("passport"))

        found = None
        if len(cnic) == 13:
            for i, row in enumerate(vals):
                row = row + [""] * (n - len(row))
                if _digits(row[IDX["cnic"]]) == cnic:
                    found = i
                    break
        if found is None and len(pp) >= 6:
            for i, row in enumerate(vals):
                row = row + [""] * (n - len(row))
                if _alnum(row[IDX["passport"]]) == pp:
                    found = i
                    break

        data = dict(data)
        data["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        if found is not None:
            row = vals[found] + [""] * (n - len(vals[found]))
            for k in KEYS:
                v = data.get(k)
                if k != "sr_no" and v not in (None, ""):
                    row[IDX[k]] = v
            rownum = found + 2
        else:
            nums = [int(r[0]) for r in vals if r and str(r[0]).strip().isdigit()]
            row = [""] * n
            for k in KEYS:
                v = data.get(k)
                if v not in (None, ""):
                    row[IDX[k]] = v
            row[0] = max(nums, default=0) + 1
            rownum = len(vals) + 2

        s.values().update(spreadsheetId=cfg.SHEET_ID, range=f"{_q(cfg.TAB_CANDIDATES)}!A{rownum}",
                          valueInputOption="RAW", body={"values": [row]}).execute()
        return {
            "sr_no": int(row[0]) if str(row[0]).isdigit() else row[0],
            "row": rownum,
            "existing": found is not None,
            "folder_link": row[IDX["folder_link"]],
            "zip_link": row[IDX["zip_link"]],
        }

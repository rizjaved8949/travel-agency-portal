import logging
import re
from typing import Any

from app.config import settings
from app.services.gauth import get_sheets_service

logger = logging.getLogger(__name__)

CANDIDATES_TAB = "Candidates"
JOBS_TAB = "Jobs"
EMAIL_APPLICATIONS_TAB = "Applications"

PLACEHOLDER_VALUES = {
    "not provided",
    "no attachment",
    "no attachments",
    "none",
    "null",
    "n/a",
    "na",
    "nil",
    "-",
    "—",
}

CANDIDATE_HEADER_ALIASES = {
    "ref_number": ("ref_number", "reference_number", "ref_no", "candidate_id"),
    "sr_no": ("sr_no", "serial_no", "serial_number", "s_no"),
    "full_name": ("full_name", "name", "candidate_name"),
    "fathers_name": ("fathers_name", "father_name"),
    "dob": ("dob", "date_of_birth", "birth_date"),
    "cnic": ("cnic", "id_card_number", "national_id", "identity_card_number"),
    "passport": ("passport", "passport_number"),
    "gulf_experience": ("gulf_experience", "gulf_foreign_experience", "foreign_experience"),
    "pakistan_experience": ("pakistan_experience", "local_experience"),
    "education": ("education", "degree", "qualification"),
    "target_role": ("target_role", "position", "position_applied", "job_title"),
    "wa_number": ("wa_number", "contact_number", "phone_number", "mobile", "mobile_number"),
    "email": ("email", "email_address"),
    "drive_folder_url": ("drive_folder_url", "drive_folder_link", "drive_folder"),
    "cv_url": (
        "cv",
        "cv_link",
        "cv_url",
        "resume",
        "resume_link",
        "resume_url",
        "cv_resume",
        "cv_drive_link",
        "link_to_cv",
        "candidate_cv",
        "google_drive_link",
        "google_drive_url",
        "drive_link",
        "document_link",
        "attachments",
        "attachment",
        "document_links",
    ),
    "zip_url": ("zip_url", "zip_link"),
    "status": ("status", "application_status"),
    "company": ("company", "employer", "client"),
    "job_code": ("job_code", "job_id", "applied_job_code"),
    "preferred_country": ("country", "preferred_country", "destination_country"),
}

EMAIL_APPLICATION_HEADER_ALIASES = {
    "ref_number": ("candidate_id", "ref_number", "reference_number", "ref_no"),
    "date_received": ("date_received", "received_at", "timestamp", "date"),
    "full_name": ("candidate_name", "full_name", "name"),
    "email": ("email", "email_address"),
    "wa_number": ("phone_number", "wa_number", "contact_number", "mobile", "mobile_number"),
    "target_role": ("position_applied", "target_role", "position", "job_title"),
    "linkedin_url": ("portfolio_linkedin", "linkedin_url", "linkedin", "portfolio"),
    "cv_url": (
        "attachments",
        "attachment",
        "document_links",
        "cv_url",
        "cv_link",
        "drive_link",
        "google_drive_link",
    ),
    "status": ("status", "application_status"),
    "preferred_country": ("country", "preferred_country", "destination_country"),
    "job_code": ("job_code", "job_id", "applied_job_code"),
    "company": ("company", "employer", "client"),
    "cnic": ("cnic", "id_card_number", "national_id"),
    "passport": ("passport", "passport_number"),
    "education": ("education", "degree", "qualification"),
}

JOB_HEADER_ALIASES = {
    "job_code": ("job_code", "job_id"),
    "company": ("company", "employer", "client"),
    "position": ("position", "job_title", "target_role"),
    "country": ("country", "destination_country"),
    "active": ("active", "is_active"),
    "slots": ("slots", "quota", "positions"),
    "salary_range": ("salary_range", "salary"),
}


def normalize_header(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")


def _clean_cell_value(value: str, *, strip_placeholders: bool = False) -> str:
    cleaned = value.strip()
    if strip_placeholders and cleaned.lower() in PLACEHOLDER_VALUES:
        return ""
    return cleaned


def _read_mapped_rows(
    values: list[list[Any]],
    aliases: dict[str, tuple[str, ...]],
    *,
    strip_placeholders: bool = False,
    auto_wa_ref: bool = True,
) -> list[dict[str, Any]]:
    if len(values) < 2:
        return []

    headers = [normalize_header(value) for value in values[0]]
    rows: list[dict[str, Any]] = []
    for row_number, raw_row in enumerate(values[1:], start=2):
        source_row = {
            header: _clean_cell_value(
                str(raw_row[index]), strip_placeholders=strip_placeholders
            )
            if index < len(raw_row) and raw_row[index] is not None
            else ""
            for index, header in enumerate(headers)
            if header
        }
        if not any(source_row.values()):
            continue

        mapped: dict[str, Any] = {"sheet_row": row_number}
        for field, names in aliases.items():
            value = next(
                (source_row[name] for name in names if source_row.get(name)),
                None,
            )
            if value is not None:
                mapped[field] = value
        if auto_wa_ref and "ref_number" not in mapped and mapped.get("sr_no"):
            serial = re.sub(r"\.0$", "", mapped["sr_no"])
            mapped["ref_number"] = f"WA-{serial}"
        rows.append(mapped)
    return rows


def read_candidate_rows(sheet_id: str | None = None) -> list[dict[str, Any]]:
    """Read all rows from the WhatsApp bot's Candidates Google Sheet tab."""
    target_sheet = sheet_id or settings.SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet:
        return []

    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=target_sheet, range=f"{CANDIDATES_TAB}!A1:Z")
        .execute()
    )
    return _read_mapped_rows(result.get("values", []), CANDIDATE_HEADER_ALIASES)


def read_email_application_rows(sheet_id: str | None = None) -> list[dict[str, Any]]:
    """Read rows from the Email Automation Applications tab (Knowledge_Base is ignored)."""
    target_sheet = sheet_id or settings.EMAIL_APPLICATIONS_SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet:
        return []

    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=target_sheet, range=f"{EMAIL_APPLICATIONS_TAB}!A1:Z")
        .execute()
    )
    return _read_mapped_rows(
        result.get("values", []),
        EMAIL_APPLICATION_HEADER_ALIASES,
        strip_placeholders=True,
        auto_wa_ref=False,
    )


def read_job_rows(sheet_id: str | None = None) -> list[dict[str, Any]]:
    """Read and map all rows from the WhatsApp bot's Jobs tab."""
    target_sheet = sheet_id or settings.SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet:
        return []

    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=target_sheet, range=f"{JOBS_TAB}!A1:Z")
        .execute()
    )
    return _read_mapped_rows(result.get("values", []), JOB_HEADER_ALIASES)


def update_candidate_sheet_row(
    sheet_row: int,
    values_by_col: list[Any],
    sheet_id: str | None = None,
) -> bool:
    """Push candidate status/job updates back to the Candidate Sheet row."""
    target_sheet = sheet_id or settings.SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet or not sheet_row:
        return False

    try:
        service.spreadsheets().values().update(
            spreadsheetId=target_sheet,
            range=f"{CANDIDATES_TAB}!A{sheet_row}:R{sheet_row}",
            valueInputOption="USER_ENTERED",
            body={"values": [values_by_col]},
        ).execute()
        return True
    except Exception as exc:
        logger.warning("Failed updating candidate sheet row %s: %s", sheet_row, exc)
        return False


def append_job_to_sheet(job_row: list[Any], sheet_id: str | None = None) -> bool:
    """Append a newly created job to the Jobs tab in the WhatsApp bot's Google Sheet."""
    target_sheet = sheet_id or settings.SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet:
        return False

    try:
        service.spreadsheets().values().append(
            spreadsheetId=target_sheet,
            range=f"{JOBS_TAB}!A:G",
            valueInputOption="USER_ENTERED",
            body={"values": [job_row]},
        ).execute()
        return True
    except Exception as exc:
        logger.warning("Failed appending job to sheet: %s", exc)
        return False


def append_email_log_to_sheet(
    ref_number: str,
    candidate_name: str,
    email: str,
    status_val: str,
    template: str,
    sent_at: str,
    success: bool,
    email_sheet_id: str | None = None,
) -> bool:
    """Append-only write to the separate Email Automation Google Sheet."""
    target_sheet = email_sheet_id or settings.EMAIL_SHEET_ID
    service = get_sheets_service()
    if not service or not target_sheet:
        return False

    row = [
        ref_number,
        candidate_name,
        email,
        status_val,
        template,
        sent_at,
        "TRUE" if success else "FALSE",
    ]
    try:
        service.spreadsheets().values().append(
            spreadsheetId=target_sheet,
            range="A:G",
            valueInputOption="USER_ENTERED",
            body={"values": [row]},
        ).execute()
        return True
    except Exception as exc:
        logger.warning("Failed appending email log to Email Sheet: %s", exc)
        return False
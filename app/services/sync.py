import hashlib
import json
import logging
import re
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Candidate, Document, Job, PortalSettings, SyncLog
from app.services.cv_parser import extract_candidate_fields, extract_cv_text
from app.services.drive import (
    download_file_from_drive,
    extract_drive_file_id,
    extract_folder_id,
    get_drive_file_metadata,
    infer_doc_type,
    list_folder_files,
    list_subfolders,
)
from app.services.sheets import (
    read_candidate_rows,
    read_email_application_rows,
    read_job_rows,
)

logger = logging.getLogger(__name__)


def _get_sheet_id(db: Session) -> str:
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if cfg and cfg.sheet_id:
        return cfg.sheet_id
    return settings.SHEET_ID


def _get_email_applications_sheet_id(db: Session) -> str:
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if cfg and cfg.email_applications_sheet_id:
        return cfg.email_applications_sheet_id
    return settings.EMAIL_APPLICATIONS_SHEET_ID


def _get_drive_root_folder_id(db: Session) -> str:
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if cfg and cfg.drive_folder_id:
        return cfg.drive_folder_id
    return settings.DRIVE_ROOT_FOLDER_ID


def _get_email_drive_folder_id(db: Session) -> str:
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    if cfg and cfg.email_drive_folder_id:
        return cfg.email_drive_folder_id
    return settings.EMAIL_DRIVE_ROOT_FOLDER_ID


def sync_sheets_to_db(db: Session) -> SyncLog:
    """Import WhatsApp Candidates/Jobs and Email Automation Applications into the portal."""
    whatsapp_sheet_id = _get_sheet_id(db)
    email_apps_sheet_id = _get_email_applications_sheet_id(db)
    rows_affected = 0
    issues: list[str] = []

    try:
        if not settings.is_google_configured:
            raise RuntimeError("Google OAuth credentials are not configured.")
        if not whatsapp_sheet_id and not email_apps_sheet_id:
            raise RuntimeError("No Google Sheet ID is configured.")

        if whatsapp_sheet_id:
            rows_affected += _sync_whatsapp_sheet(db, whatsapp_sheet_id, issues)

        if email_apps_sheet_id:
            rows_affected += _sync_email_applications_sheet(db, email_apps_sheet_id, issues)

        db.commit()
    except Exception as exc:
        db.rollback()
        rows_affected = 0
        logger.exception("Sheets sync failed")
        issues.append(f"Sync failed: {exc}")

    log_entry = SyncLog(
        ran_at=datetime.now(timezone.utc),
        direction="sheets->db",
        rows_affected=rows_affected,
        errors="; ".join(issues) or None,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry


def _sync_whatsapp_sheet(db: Session, sheet_id: str, issues: list[str]) -> int:
    rows_affected = 0
    job_rows = read_job_rows(sheet_id=sheet_id)
    candidate_rows = read_candidate_rows(sheet_id=sheet_id)

    for row in job_rows:
        job_code = _clean(row.get("job_code"))
        company = _clean(row.get("company"))
        position = _clean(row.get("position"))
        if not job_code or not company or not position:
            issues.append(
                f"Jobs row {row.get('sheet_row', '?')} skipped: job ID, company, "
                "or position is missing."
            )
            continue

        job = db.query(Job).filter(Job.job_code == job_code).first()
        country = _clean(row.get("country"))
        slots = _parse_integer(row.get("slots"))
        salary_range = _clean(row.get("salary_range"))
        active = _parse_active(row.get("active"))
        if job:
            job.company = company
            job.position = position
            if country:
                job.country = country
            if slots is not None:
                job.slots = slots
            if salary_range:
                job.salary_range = salary_range
            if active is not None:
                job.active = active
        else:
            job = Job(
                job_code=job_code,
                company=company,
                position=position,
                country=country or "United Arab Emirates",
                slots=slots if slots is not None else 1,
                salary_range=salary_range or None,
                active=True if active is None else active,
            )
            db.add(job)
        db.flush()
        rows_affected += 1

    for row in candidate_rows:
        row_number = _parse_integer(row.get("sheet_row"))
        drive_files, explicit_cv_ids, folder_url = _resolve_drive_files(
            row, issues, label_prefix="Candidates"
        )
        cv_file = _select_cv_file(drive_files, explicit_cv_ids)
        cv_fields = _extract_fields_from_cv(
            cv_file, row_number, issues, label_prefix="Candidates"
        )

        cv_file_id = cv_file.get("id") if cv_file else None
        ref_number = _candidate_reference(row, cv_file_id, prefix="WA")
        if not ref_number:
            issues.append(
                f"Candidates row {row_number or '?'} skipped: no stable reference "
                "or identifying value was available."
            )
            continue

        sheet_name = _clean(row.get("full_name"))
        cv_name = _clean(cv_fields.get("full_name"))
        candidate_name = sheet_name or cv_name or f"Candidate {ref_number}"
        candidate = _find_candidate(
            db,
            ref_number=ref_number,
            email=_clean(row.get("email")) or _clean(cv_fields.get("email")),
            phone=_clean(row.get("wa_number")) or _clean(cv_fields.get("wa_number")),
            cnic=_clean(row.get("cnic")) or _clean(cv_fields.get("cnic")),
            drive_file_ids=[item["id"] for item in drive_files],
        )
        is_new = candidate is None
        if is_new:
            candidate = Candidate(
                ref_number=ref_number,
                full_name=candidate_name,
                source="WhatsApp Google Sheets",
                skills=json.dumps([]),
            )
            db.add(candidate)
            db.flush()
        elif sheet_name:
            candidate.full_name = sheet_name
        elif cv_name and _is_placeholder_name(candidate.full_name, candidate.ref_number):
            candidate.full_name = cv_name

        field_map = {
            "fathers_name": "fathers_name",
            "cnic": "cnic",
            "passport": "passport",
            "gulf_experience": "gulf_experience",
            "pakistan_experience": "pakistan_experience",
            "education": "education",
            "email": "email",
            "wa_number": "wa_number",
            "target_role": "target_role",
            "preferred_country": "preferred_country",
            "zip_url": "zip_url",
        }
        for source_field, target_field in field_map.items():
            value = _clean(row.get(source_field))
            if value:
                setattr(candidate, target_field, value)

        dob_value = _clean(row.get("dob"))
        parsed_dob = _parse_sheet_date(dob_value) if dob_value else None
        if parsed_dob:
            candidate.dob = parsed_dob
        elif dob_value:
            issues.append(
                f"Candidates row {row_number or '?'}: sheet date of birth could "
                "not be parsed; CV data or an existing value was retained."
            )

        raw_status = _clean(row.get("status"))
        status = _map_candidate_status(raw_status)
        if status:
            if is_new or candidate.status in {"new", "docs_pending"} or status not in {"new", "docs_pending"}:
                candidate.status = status
        elif raw_status:
            issues.append(
                f"Candidates row {row_number or '?'}: unrecognized status was "
                "ignored."
            )

        if row_number is not None:
            candidate.sheet_row = row_number
        if folder_url:
            candidate.drive_folder_url = folder_url

        matched_job = _match_job_for_row(db, row)
        if matched_job:
            candidate.applied_job_id = matched_job.id
            if not candidate.preferred_country and matched_job.country:
                candidate.preferred_country = matched_job.country

        _fill_missing_candidate_fields(candidate, cv_fields)
        if candidate.passport and not candidate.passport_status:
            candidate.passport_status = "Ready"
        if not sheet_name and not cv_name and not candidate.notes:
            candidate.notes = "Name was not available in the sheet or extractable from the CV; review required."

        db.flush()
        rows_affected += 1
        _save_drive_documents(
            db,
            candidate,
            drive_files,
            cv_file_id,
            row_number,
            issues,
            label_prefix="Candidates",
        )

    return rows_affected


def _is_sample_email_row(row: dict) -> bool:
    name = _clean(row.get("full_name")).lower()
    email = _clean(row.get("email")).lower()
    if "sample" in name or "delete row" in name:
        return True
    if email.endswith("@example.com"):
        return True
    return False


def _clean_email_subject_role(raw_role: str) -> str:
    cleaned = re.sub(r"^(?:re|fwd|fw)\s*:\s*", "", raw_role.strip(), flags=re.I).strip()
    return cleaned


def _infer_country_from_text(text: str) -> str | None:
    lower = (text or "").lower()
    country_hints = (
        (("saudi", "saudia", "ksa", "riyadh", "jeddah", "dammam"), "Saudi Arabia"),
        (("uae", "united arab emirates", "dubai", "abu dhabi", "sharjah"), "United Arab Emirates"),
        (("qatar", "doha"), "Qatar"),
        (("oman", "muscat"), "Oman"),
        (("bahrain", "manama"), "Bahrain"),
        (("kuwait",), "Kuwait"),
    )
    for keywords, country_name in country_hints:
        if any(kw in lower for kw in keywords):
            return country_name
    return None


def _extract_first_valid_url(raw: str) -> str | None:
    for line in re.split(r"[\s,;]+", raw or ""):
        token = line.strip()
        if token.startswith(("http://", "https://")):
            return token
    return None


def _sync_email_applications_sheet(db: Session, sheet_id: str, issues: list[str]) -> int:
    rows_affected = 0
    app_rows = read_email_application_rows(sheet_id=sheet_id)

    for row in app_rows:
        if _is_sample_email_row(row):
            continue

        row_number = _parse_integer(row.get("sheet_row"))
        drive_files, explicit_cv_ids, folder_url = _resolve_drive_files(
            row, issues, label_prefix="Email Applications"
        )
        cv_file = _select_cv_file(drive_files, explicit_cv_ids)
        cv_fields = _extract_fields_from_cv(
            cv_file, row_number, issues, label_prefix="Email Applications"
        )

        cv_file_id = cv_file.get("id") if cv_file else None
        ref_number = _candidate_reference(row, cv_file_id, prefix="EM")
        if not ref_number:
            issues.append(
                f"Email Applications row {row_number or '?'} skipped: no Candidate_ID "
                "or identifying value was available."
            )
            continue

        sheet_name = _clean(row.get("full_name"))
        cv_name = _clean(cv_fields.get("full_name"))
        candidate_name = sheet_name or cv_name or f"Candidate {ref_number}"
        candidate = _find_candidate(
            db,
            ref_number=ref_number,
            email=_clean(row.get("email")) or _clean(cv_fields.get("email")),
            phone=_clean(row.get("wa_number")) or _clean(cv_fields.get("wa_number")),
            cnic=_clean(row.get("cnic")) or _clean(cv_fields.get("cnic")),
            drive_file_ids=[item["id"] for item in drive_files],
        )
        is_new = candidate is None
        if is_new:
            candidate = Candidate(
                ref_number=ref_number,
                full_name=candidate_name,
                source="Email Automation",
                skills=json.dumps([]),
            )
            db.add(candidate)
            db.flush()
        elif sheet_name:
            candidate.full_name = sheet_name
        elif cv_name and _is_placeholder_name(candidate.full_name, candidate.ref_number):
            candidate.full_name = cv_name

        for source_field, target_field in (
            ("email", "email"),
            ("wa_number", "wa_number"),
            ("cnic", "cnic"),
            ("passport", "passport"),
            ("education", "education"),
            ("preferred_country", "preferred_country"),
        ):
            value = _clean(row.get(source_field))
            if value:
                setattr(candidate, target_field, value)

        raw_role = _clean_email_subject_role(_clean(row.get("target_role")))
        if raw_role:
            candidate.target_role = raw_role
            if not candidate.preferred_country:
                inferred_country = _infer_country_from_text(raw_role)
                if inferred_country:
                    candidate.preferred_country = inferred_country

        linkedin_url = _extract_first_valid_url(_clean(row.get("linkedin_url")))
        if linkedin_url:
            candidate.linkedin_url = linkedin_url

        raw_status = _clean(row.get("status"))
        status = _map_candidate_status(raw_status)
        if status:
            if is_new or candidate.status in {"new", "docs_pending"} or status not in {"new", "docs_pending"}:
                candidate.status = status

        if folder_url:
            candidate.drive_folder_url = folder_url

        matched_job = _match_job_for_row(db, {**row, "target_role": raw_role})
        if matched_job:
            candidate.applied_job_id = matched_job.id
            if not candidate.preferred_country and matched_job.country:
                candidate.preferred_country = matched_job.country

        _fill_missing_candidate_fields(candidate, cv_fields)
        if candidate.passport and not candidate.passport_status:
            candidate.passport_status = "Ready"

        db.flush()
        rows_affected += 1
        _save_drive_documents(
            db,
            candidate,
            drive_files,
            cv_file_id,
            row_number,
            issues,
            label_prefix="Email Applications",
        )

    return rows_affected


def _match_job_for_row(db: Session, row: dict) -> Job | None:
    job_code = _clean(row.get("job_code"))
    if job_code:
        job = db.query(Job).filter(Job.job_code == job_code).first()
        if job:
            return job
    position = _clean(row.get("target_role"))
    company = _clean(row.get("company"))
    if position and company:
        job = (
            db.query(Job)
            .filter(Job.position.ilike(position), Job.company.ilike(company))
            .first()
        )
        if job:
            return job
    if position:
        return db.query(Job).filter(Job.position.ilike(position)).first()
    return None


def _clean(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _parse_integer(value: object) -> int | None:
    raw = _clean(value).replace(",", "")
    if not raw:
        return None
    try:
        return int(float(raw))
    except ValueError:
        return None


def _parse_active(value: str | None) -> bool | None:
    normalized = (value or "").strip().lower()
    if normalized in {"true", "yes", "1", "active", "open"}:
        return True
    if normalized in {"false", "no", "0", "inactive", "closed", "filled"}:
        return False
    return None


def _parse_sheet_date(value: str | None) -> date | None:
    raw = (value or "")[:10].strip()
    if not raw:
        return None
    for date_format in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%m/%d/%Y",
        "%d.%m.%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%b %d, %Y",
        "%B %d, %Y",
    ):
        try:
            return datetime.strptime(raw, date_format).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _map_candidate_status(value: str | None) -> str | None:
    normalized = re.sub(r"[^a-z]+", "_", (value or "").strip().lower()).strip("_")
    if not normalized:
        return None
    return {
        "new": "new",
        "received": "new",
        "pending": "new",
        "registered": "new",
        "complete": "new",
        "completed": "new",
        "shortlisted": "shortlisted",
        "docs_pending": "docs_pending",
        "documents_pending": "docs_pending",
        "processing": "processing",
        "in_progress": "processing",
        "deployed": "deployed",
        "rejected": "rejected",
    }.get(normalized)


def _candidate_reference(
    row: dict,
    cv_file_id: str | None,
    *,
    prefix: str = "WA",
) -> str | None:
    existing_ref = _clean(row.get("ref_number"))
    if existing_ref:
        return existing_ref
    serial = re.sub(r"\.0$", "", _clean(row.get("sr_no")))
    if serial:
        return f"{prefix}-{serial}"
    if cv_file_id:
        digest = hashlib.sha256(cv_file_id.encode("utf-8")).hexdigest()[:14].upper()
        return f"CV-{digest}"
    identity = _clean(row.get("email") or row.get("wa_number") or row.get("cnic"))
    if identity:
        digest = hashlib.sha256(identity.casefold().encode("utf-8")).hexdigest()[:14].upper()
        return f"{prefix}-{digest}"
    row_number = _parse_integer(row.get("sheet_row"))
    return f"{prefix}-ROW-{row_number}" if row_number else None


def _resolve_drive_files(
    row: dict,
    issues: list[str],
    *,
    label_prefix: str = "Candidates",
) -> tuple[list[dict], set[str], str | None]:
    files: dict[str, dict] = {}
    explicit_cv_ids: set[str] = set()
    folder_url: str | None = None
    row_number = row.get("sheet_row", "?")
    folder_links: set[str] = set()

    def add_folder(link: str) -> None:
        nonlocal folder_url
        folder_id = extract_folder_id(link)
        if not folder_id or folder_id in folder_links:
            return
        folder_links.add(folder_id)
        folder_url = folder_url or link
        try:
            listed = list_folder_files(link, raise_errors=True, exclude_zips=True)
        except Exception as exc:
            issues.append(
                f"{label_prefix} row {row_number}: Drive folder could not be listed "
                f"({type(exc).__name__}); check sharing permissions."
            )
            return
        if not listed:
            issues.append(
                f"{label_prefix} row {row_number}: Drive folder returned no files."
            )
        for item in listed:
            file_id = item.get("id")
            if file_id:
                files[file_id] = item

    def add_direct_file(link: str, is_cv: bool) -> None:
        file_id = extract_drive_file_id(link)
        if not file_id:
            issues.append(f"{label_prefix} row {row_number}: an invalid Drive file link was skipped.")
            return
        metadata = get_drive_file_metadata(file_id)
        files[file_id] = metadata or {
            "id": file_id,
            "name": "Candidate CV" if is_cv else f"Drive document {file_id[-6:]}",
        }
        if is_cv:
            explicit_cv_ids.add(file_id)
        if not metadata:
            issues.append(
                f"{label_prefix} row {row_number}: Drive file link was saved, but its "
                "metadata could not be read; check file sharing."
            )

    folder_link = _clean(row.get("drive_folder_url"))
    if folder_link:
        if extract_folder_id(folder_link):
            add_folder(folder_link)
        else:
            add_direct_file(folder_link, is_cv=True)

    for field in ("cv_url", "attachments"):
        link_value = _clean(row.get(field))
        if not link_value:
            continue
        for link in re.split(r"[\n;|]+|,\s*(?=https?://)", link_value):
            link = link.strip()
            if not link:
                continue
            if extract_folder_id(link):
                add_folder(link)
            else:
                add_direct_file(link, is_cv=True)

    return list(files.values()), explicit_cv_ids, folder_url


def _select_cv_file(files: list[dict], explicit_cv_ids: set[str]) -> dict | None:
    if not files:
        return None
    for item in files:
        if item.get("id") in explicit_cv_ids:
            return item
    named_cvs = [
        item
        for item in files
        if re.search(r"\b(cv|resume|curriculum)\b", _clean(item.get("name")), re.I)
    ]
    if named_cvs:
        return named_cvs[0]
    readable = []
    for item in files:
        name = _clean(item.get("name")).lower()
        mime_type = _clean(item.get("mimeType")).lower()
        if infer_doc_type(name) in {"cnic", "passport", "photo"}:
            continue
        if (
            name.endswith((".pdf", ".docx", ".txt"))
            or mime_type in {
                "application/pdf",
                "application/vnd.google-apps.document",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "text/plain",
            }
        ):
            readable.append(item)
    return readable[0] if len(readable) == 1 else None


def _extract_fields_from_cv(
    cv_file: dict | None,
    row_number: object,
    issues: list[str],
    *,
    label_prefix: str = "Candidates",
) -> dict:
    if not cv_file:
        return {}
    file_id = cv_file.get("id")
    if not file_id:
        return {}
    content = download_file_from_drive(file_id)
    if not content:
        issues.append(
            f"{label_prefix} row {row_number or '?'}: CV link is attached, but its content "
            "could not be downloaded; check Drive permissions."
        )
        return {}
    try:
        text = extract_cv_text(
            content,
            _clean(cv_file.get("name")) or "candidate-cv",
            _clean(cv_file.get("mimeType")),
        )
        if not text:
            issues.append(
                f"{label_prefix} row {row_number or '?'}: CV is linked but has no extractable "
                "text; scanned/image-only files need manual review."
            )
            return {}
        fields = extract_candidate_fields(text)
    except Exception as exc:
        issues.append(
            f"{label_prefix} row {row_number or '?'}: CV text extraction failed "
            f"({type(exc).__name__}); the Drive link remains attached."
        )
        return {}
    if not fields:
        issues.append(
            f"{label_prefix} row {row_number or '?'}: CV text was read, but no supported "
            "profile fields were confidently identified."
        )
    return fields


def _find_candidate(
    db: Session,
    *,
    ref_number: str,
    email: str,
    phone: str,
    cnic: str = "",
    drive_file_ids: list[str],
) -> Candidate | None:
    candidate = db.query(Candidate).filter(Candidate.ref_number == ref_number).first()
    if candidate:
        return candidate
    if email:
        candidate = db.query(Candidate).filter(Candidate.email.ilike(email)).first()
        if candidate:
            return candidate
    phone_digits = re.sub(r"\D", "", phone)
    if phone_digits:
        for existing in db.query(Candidate).filter(Candidate.wa_number.isnot(None)).all():
            if re.sub(r"\D", "", existing.wa_number or "") == phone_digits:
                return existing
    cnic_digits = re.sub(r"\D", "", cnic)
    if len(cnic_digits) == 13:
        for existing in db.query(Candidate).filter(Candidate.cnic.isnot(None)).all():
            if re.sub(r"\D", "", existing.cnic or "") == cnic_digits:
                return existing
    if drive_file_ids:
        document = (
            db.query(Document)
            .filter(Document.drive_file_id.in_(drive_file_ids))
            .first()
        )
        if document:
            return db.query(Candidate).filter(Candidate.id == document.candidate_id).first()
    return None


def _fill_missing_candidate_fields(candidate: Candidate, fields: dict) -> None:
    scalar_fields = (
        "full_name",
        "fathers_name",
        "dob",
        "cnic",
        "passport",
        "gulf_experience",
        "pakistan_experience",
        "education",
        "email",
        "wa_number",
        "target_role",
        "years_experience",
    )
    for field in scalar_fields:
        value = fields.get(field)
        current = getattr(candidate, field)
        if value and (not current or (field == "full_name" and _is_placeholder_name(current, candidate.ref_number))):
            setattr(candidate, field, value)
    skills = fields.get("skills")
    try:
        current_skills = json.loads(candidate.skills or "[]")
    except (json.JSONDecodeError, TypeError):
        current_skills = [item.strip() for item in (candidate.skills or "").split(",") if item.strip()]
    if skills and not current_skills:
        candidate.skills = json.dumps(skills)


def _is_placeholder_name(value: str | None, ref_number: str) -> bool:
    return not value or value.strip().casefold() in {
        f"candidate {ref_number}".casefold(),
        "unknown candidate",
    }


def _save_drive_documents(
    db: Session,
    candidate: Candidate,
    files: list[dict],
    cv_file_id: str | None,
    row_number: object,
    issues: list[str],
    *,
    label_prefix: str = "Candidates",
) -> None:
    for item in files:
        file_id = item.get("id")
        if not file_id:
            continue
        existing = db.query(Document).filter(Document.drive_file_id == file_id).first()
        if existing:
            if existing.candidate_id != candidate.id:
                issues.append(
                    f"{label_prefix} row {row_number or '?'}: a Drive file is already linked "
                    "to a different candidate; it was not reassigned."
                )
            continue
        file_name = _clean(item.get("name")) or f"Drive document {file_id[-6:]}"
        db.add(
            Document(
                candidate_id=candidate.id,
                file_name=file_name,
                drive_file_id=file_id,
                doc_type="cv" if file_id == cv_file_id else infer_doc_type(file_name),
            )
        )


def _link_unassigned_root_folders(
    db: Session,
    root_folder_id: str,
    issues: list[str],
) -> None:
    """Match {sr_no:04d}_{name}_{cnic} folders in WhatsApp root Drive to unlinked candidates."""
    if not root_folder_id:
        return
    try:
        subfolders = list_subfolders(root_folder_id, raise_errors=True)
    except Exception as exc:
        issues.append(
            f"WhatsApp root Drive folder could not be listed ({type(exc).__name__}); check sharing permissions."
        )
        return

    by_sr: dict[int, str] = {}
    by_cnic: dict[str, str] = {}
    for folder in subfolders:
        fid = folder.get("id")
        fname = _clean(folder.get("name"))
        if not fid or not fname:
            continue
        url = folder.get("webViewLink") or f"https://drive.google.com/drive/folders/{fid}"
        m_sr = re.match(r"^0*(\d+)_", fname)
        if m_sr:
            by_sr[int(m_sr.group(1))] = url
        m_cnic = re.search(r"(\d{13})$", fname)
        if m_cnic:
            by_cnic[m_cnic.group(1)] = url

    unlinked = (
        db.query(Candidate)
        .filter((Candidate.drive_folder_url.is_(None)) | (Candidate.drive_folder_url == ""))
        .all()
    )
    for candidate in unlinked:
        matched_url: str | None = None
        m_ref = re.match(r"^WA-(\d+)$", _clean(candidate.ref_number), re.I)
        if m_ref and int(m_ref.group(1)) in by_sr:
            matched_url = by_sr[int(m_ref.group(1))]
        if not matched_url and candidate.cnic:
            cnic_digits = re.sub(r"\D", "", candidate.cnic)
            if cnic_digits in by_cnic:
                matched_url = by_cnic[cnic_digits]
        if matched_url:
            candidate.drive_folder_url = matched_url


def _norm_name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def _sync_email_drive_folder(
    db: Session,
    email_drive_folder_id: str,
    issues: list[str],
) -> int:
    """Scan flat files in Candidate_CVs (<Candidate Name>_Doc1_<filename>) and link to Email candidates."""
    if not email_drive_folder_id:
        return 0
    try:
        files = list_folder_files(
            email_drive_folder_id,
            raise_errors=True,
            exclude_zips=True,
        )
    except Exception as exc:
        issues.append(
            f"Email Automation Drive folder could not be listed ({type(exc).__name__}); check sharing permissions."
        )
        return 0

    candidates = db.query(Candidate).all()
    by_norm_name: dict[str, Candidate] = {}
    for cand in candidates:
        key = _norm_name_key(cand.full_name)
        if key and (key not in by_norm_name or cand.source == "Email Automation"):
            by_norm_name[key] = cand

    rows_affected = 0
    for f in files:
        file_id = f.get("id")
        file_name = _clean(f.get("name"))
        if not file_id or not file_name:
            continue
        if db.query(Document).filter(Document.drive_file_id == file_id).first():
            continue

        matched_candidate: Candidate | None = None
        prefix = re.split(r"_doc\d*_", file_name, maxsplit=1, flags=re.I)[0]
        norm_prefix = _norm_name_key(prefix)
        if norm_prefix and norm_prefix in by_norm_name:
            matched_candidate = by_norm_name[norm_prefix]
        else:
            norm_full_file = _norm_name_key(file_name)
            for key, cand in by_norm_name.items():
                if len(key) >= 4 and key in norm_full_file:
                    matched_candidate = cand
                    break

        if not matched_candidate:
            continue

        inferred = infer_doc_type(file_name)
        doc_type = "cv" if inferred == "cv" or re.search(r"_doc1_", file_name, re.I) else inferred
        db.add(
            Document(
                candidate_id=matched_candidate.id,
                file_name=file_name,
                drive_file_id=file_id,
                doc_type=doc_type,
            )
        )
        rows_affected += 1

        if doc_type == "cv":
            cv_fields = _extract_fields_from_cv(
                f, matched_candidate.sheet_row, issues, label_prefix="Email Drive"
            )
            _fill_missing_candidate_fields(matched_candidate, cv_fields)

    return rows_affected


def sync_drive_to_db(db: Session) -> SyncLog:
    """Scan WhatsApp candidate folders and Email Automation Drive folder for new documents."""
    rows_affected = 0
    issues: list[str] = []

    try:
        if not settings.is_google_configured:
            raise RuntimeError("Google OAuth credentials are not configured.")

        root_folder_id = _get_drive_root_folder_id(db)
        email_drive_folder_id = _get_email_drive_folder_id(db)

        _link_unassigned_root_folders(db, root_folder_id, issues)
        db.flush()

        candidates = (
            db.query(Candidate)
            .filter(Candidate.drive_folder_url.isnot(None), Candidate.drive_folder_url != "")
            .all()
        )
        for candidate in candidates:
            if email_drive_folder_id and extract_folder_id(candidate.drive_folder_url) == extract_folder_id(email_drive_folder_id):
                continue
            try:
                files = list_folder_files(
                    candidate.drive_folder_url,
                    raise_errors=True,
                    exclude_zips=True,
                )
            except Exception as exc:
                issues.append(
                    f"{candidate.full_name} ({candidate.ref_number}): Drive folder could not be listed "
                    f"({type(exc).__name__}); check sharing permissions."
                )
                continue

            cv_file = _select_cv_file(files, set())
            cv_file_id = cv_file.get("id") if cv_file else None
            if cv_file and _is_placeholder_name(candidate.full_name, candidate.ref_number):
                cv_fields = _extract_fields_from_cv(cv_file, candidate.sheet_row, issues)
                _fill_missing_candidate_fields(candidate, cv_fields)

            existing_drive_ids = {
                d.drive_file_id for d in candidate.documents if d.drive_file_id
            }
            for f in files:
                file_id = f.get("id")
                file_name = f.get("name", "document")
                if not file_id or file_id in existing_drive_ids:
                    continue
                doc = Document(
                    candidate_id=candidate.id,
                    file_name=file_name,
                    drive_file_id=file_id,
                    doc_type="cv" if file_id == cv_file_id else infer_doc_type(file_name),
                )
                db.add(doc)
                rows_affected += 1

        if email_drive_folder_id:
            rows_affected += _sync_email_drive_folder(db, email_drive_folder_id, issues)

        db.commit()
    except Exception as exc:
        db.rollback()
        rows_affected = 0
        logger.exception("Drive sync failed")
        issues.append(f"Sync failed: {exc}")

    log_entry = SyncLog(
        ran_at=datetime.now(timezone.utc),
        direction="drive->db",
        rows_affected=rows_affected,
        errors="; ".join(issues) or None,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry
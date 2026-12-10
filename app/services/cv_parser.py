import io
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from docx import Document as WordDocument
from pypdf import PdfReader


def extract_cv_text(content: bytes, file_name: str, mime_type: str = "") -> str:
    suffix = Path(file_name).suffix.lower()
    if (
        suffix == ".pdf"
        or content.startswith(b"%PDF-")
        or mime_type == "application/pdf"
        or mime_type == "application/vnd.google-apps.document"
    ):
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if suffix == ".docx" or mime_type == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ):
        document = WordDocument(io.BytesIO(content))
        return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
    if suffix in {".txt", ".text"} or mime_type.startswith("text/"):
        return content.decode("utf-8", errors="replace").strip()
    return ""


def extract_candidate_fields(text: str) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if not text.strip():
        return fields

    labels = {
        "full_name": r"(?:full\s+name|candidate\s+name|name)",
        "fathers_name": r"(?:father'?s?\s+name|father\s+name)",
        "dob": r"(?:date\s+of\s+birth|dob|birth\s+date)",
        "passport": r"(?:passport(?:\s*(?:number|no\.?|#))?)",
        "education": r"(?:education|qualification|degree)",
        "target_role": r"(?:target\s+role|position\s+applied|job\s+title|occupation)",
        "gulf_experience": r"(?:gulf(?:\s*/\s*foreign)?|foreign)\s+experience",
        "pakistan_experience": r"(?:pakistan|local)\s+experience",
    }
    for field, label_pattern in labels.items():
        value = _label_value(text, label_pattern)
        if not value:
            continue
        if field == "dob":
            parsed = _parse_date(value)
            if parsed:
                fields[field] = parsed
        else:
            fields[field] = value[:240]

    if "full_name" not in fields:
        name = _extract_header_name(text)
        if name:
            fields["full_name"] = name

    email_match = re.search(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        text,
        re.IGNORECASE,
    )
    if email_match:
        fields["email"] = email_match.group(0).strip(".,;")

    cnic_match = re.search(r"\b\d{5}[- ]?\d{7}[- ]?\d\b", text)
    if cnic_match:
        fields["cnic"] = re.sub(r"\s+", "-", cnic_match.group(0))

    phone_match = re.search(
        r"(?im)^[ \t]*(?:phone|mobile|whatsapp|contact)(?:[ \t]*(?:number|no\.?))?"
        r"[ \t]*[:\-]?[ \t]*(\+?\d[\d \t().-]{6,}\d)",
        text,
    )
    if phone_match:
        fields["wa_number"] = re.sub(r"[ \t]+", " ", phone_match.group(1)).strip()

    experience_match = re.search(
        r"(?im)^[ \t]*(?:(?:total|overall|professional|work)[ \t]+)?experience"
        r"[ \t]*[:\-]?[ \t]*"
        r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)",
        text,
    ) or re.search(
        r"(?i)(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+"
        r"(?:of\s+)?(?:professional\s+|work\s+)?experience",
        text,
    )
    if experience_match:
        fields["years_experience"] = float(experience_match.group(1))

    skills_match = re.search(r"(?im)^\s*skills?\s*[:\-]\s*(.+)$", text)
    if skills_match:
        fields["skills"] = [
            item.strip()
            for item in re.split(r"[,;|]", skills_match.group(1))
            if item.strip()
        ][:30]

    return fields


def _label_value(text: str, label_pattern: str) -> str | None:
    match = re.search(
        rf"(?im)^\s*{label_pattern}\s*(?:[:\-]\s*|\s{{2,}})([^\r\n]+)",
        text,
    )
    if match:
        value = match.group(1).strip()
        if value:
            return value

    match = re.search(
        rf"(?im)^\s*{label_pattern}\s*[:\-]?\s*$\s*([^\r\n]+)",
        text,
    )
    return match.group(1).strip() if match else None


def _parse_date(value: str) -> date | None:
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
            return datetime.strptime(value[:10].strip(), date_format).date()
        except ValueError:
            continue
    try:
        return date.fromisoformat(value[:10].strip())
    except ValueError:
        return None


def _extract_header_name(text: str) -> str | None:
    excluded = {
        "curriculum vitae",
        "resume",
        "cv",
        "profile",
        "professional profile",
    }
    role_terms = {
        "accountant",
        "developer",
        "driver",
        "electrician",
        "engineer",
        "manager",
        "nurse",
        "officer",
        "plumber",
        "technician",
        "teacher",
        "welder",
    }
    for line in text.splitlines()[:6]:
        value = re.sub(r"^[\s#*•-]+", "", line).strip()
        if not value or value.casefold() in excluded or len(value) > 60:
            continue
        words = value.split()
        if not 2 <= len(words) <= 4:
            continue
        if not all(re.fullmatch(r"[A-Za-z][A-Za-z'.-]*", word) for word in words):
            continue
        if any(word.casefold() in role_terms for word in words):
            continue
        return value
    return None

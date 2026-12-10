import logging
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Candidate, EmailLog, EmailTemplate, Job, PortalSettings
from app.services.sheets import append_email_log_to_sheet

logger = logging.getLogger(__name__)

STATUS_TEMPLATE_MAP: dict[str, str] = {
    "new": "application_received",
    "shortlisted": "shortlisted",
    "docs_pending": "documents_required",
    "processing": "visa_processing",
    "deployed": "deployed_congratulations",
    "rejected": "application_rejected",
}


def render_template_text(template_str: str, variables: dict[str, str]) -> str:
    rendered = template_str
    for key, value in variables.items():
        rendered = rendered.replace(f"{{{{{key}}}}}", value).replace(f"{{{key}}}", value)
    return rendered


def _send_via_sendgrid(to_email: str, subject: str, body_html: str, body_text: str) -> None:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail

    message = Mail(
        from_email=settings.FROM_EMAIL,
        to_emails=to_email,
        subject=subject,
        html_content=body_html,
        plain_text_content=body_text,
    )
    sg = SendGridAPIClient(settings.SENDGRID_API_KEY)
    sg.send(message)


def _send_via_smtp(to_email: str, subject: str, body_html: str, body_text: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.FROM_EMAIL
    msg["To"] = to_email
    msg.attach(MIMEText(body_text, "plain"))
    msg.attach(MIMEText(body_html, "html"))

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.FROM_EMAIL, [to_email], msg.as_string())


def dispatch_email(to_email: str, subject: str, body_html: str, body_text: str) -> tuple[bool, Optional[str]]:
    """Send an email via SendGrid (if configured) or SMTP. Logs cleanly in local dev when unconfigured."""
    try:
        if settings.SENDGRID_API_KEY:
            _send_via_sendgrid(to_email, subject, body_html, body_text)
            return True, None
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            _send_via_smtp(to_email, subject, body_html, body_text)
            return True, None
        logger.info(
            "Email simulated in local dev mode -> to=%s subject=%s", to_email, subject
        )
        return True, None
    except Exception as exc:
        logger.error("Email send failed for %s: %s", to_email, exc)
        return False, str(exc)


def send_candidate_email(
    db: Session,
    candidate: Candidate,
    trigger: str,
    template_name: Optional[str] = None,
    custom_subject: Optional[str] = None,
    custom_body_text: Optional[str] = None,
    custom_body_html: Optional[str] = None,
) -> EmailLog:
    """Look up template, fill variables, send to candidate, and log DB + Sheet."""
    resolved_template_name = template_name or STATUS_TEMPLATE_MAP.get(
        trigger, "application_received"
    )
    tmpl = (
        db.query(EmailTemplate)
        .filter(EmailTemplate.name == resolved_template_name)
        .first()
    )
    portal_cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()
    agency_name = portal_cfg.agency_name if portal_cfg else settings.AGENCY_NAME

    job: Job | None = None
    if candidate.applied_job_id:
        job = db.query(Job).filter(Job.id == candidate.applied_job_id).first()

    variables = {
        "candidate_name": candidate.full_name,
        "job_position": job.position if job else (candidate.target_role or "Overseas Role"),
        "company": job.company if job else "Gulf Employer",
        "ref_number": candidate.ref_number,
        "agency_name": agency_name,
    }

    subject = custom_subject or (
        render_template_text(tmpl.subject, variables)
        if tmpl
        else f"Application Update — {variables['ref_number']}"
    )
    body_text = custom_body_text or (
        render_template_text(tmpl.body_text, variables)
        if tmpl
        else f"Hello {candidate.full_name}, your application status is now {trigger}."
    )
    body_html = custom_body_html or (
        render_template_text(tmpl.body_html, variables)
        if tmpl
        else f"<p>{body_text}</p>"
    )

    recipients: list[str] = []
    if candidate.email:
        recipients.append(candidate.email)

    if not recipients:
        success, error = False, "Candidate has no email address on record"
    else:
        success, error = True, None
        for recipient in recipients:
            ok, err = dispatch_email(recipient, subject, body_html, body_text)
            if not ok:
                success = False
                error = err

    now = datetime.now(timezone.utc)
    log_entry = EmailLog(
        candidate_id=candidate.id,
        trigger=trigger,
        template=resolved_template_name,
        sent_at=now,
        success=success,
        error=error,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)

    email_sheet_id = (
        portal_cfg.email_sheet_id
        if portal_cfg and portal_cfg.email_sheet_id
        else settings.EMAIL_SHEET_ID
    )
    append_email_log_to_sheet(
        ref_number=candidate.ref_number,
        candidate_name=candidate.full_name,
        email=candidate.email or "",
        status_val=trigger,
        template=resolved_template_name,
        sent_at=now.isoformat(),
        success=success,
        email_sheet_id=email_sheet_id,
    )
    return log_entry

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.db import get_db
from app.models import Candidate, EmailLog, EmailTemplate, User
from app.schemas import (
    EmailLogOut,
    EmailSendRequest,
    EmailTemplateOut,
    EmailTemplateUpdate,
)
from app.services.email import send_candidate_email

router = APIRouter(prefix="/email", tags=["Email"])


@router.post("/send", response_model=EmailLogOut)
def manual_send_email(
    payload: EmailSendRequest,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    candidate = db.query(Candidate).filter(Candidate.id == payload.candidate_id).first()
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    log_entry = send_candidate_email(
        db=db,
        candidate=candidate,
        trigger="manual",
        template_name=payload.template_name,
        custom_subject=payload.subject,
        custom_body_text=payload.body_text,
        custom_body_html=payload.body_html,
    )
    return EmailLogOut.model_validate(log_entry)


@router.get("/templates", response_model=list[EmailTemplateOut])
def list_templates(
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    templates = db.query(EmailTemplate).order_by(EmailTemplate.name.asc()).all()
    return [EmailTemplateOut.model_validate(t) for t in templates]


@router.put("/templates/{name}", response_model=EmailTemplateOut)
def update_template(
    name: str,
    payload: EmailTemplateUpdate,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    tmpl = db.query(EmailTemplate).filter(EmailTemplate.name == name).first()
    if not tmpl:
        raise HTTPException(status_code=404, detail="Email template not found")

    tmpl.subject = payload.subject
    tmpl.body_html = payload.body_html
    tmpl.body_text = payload.body_text
    db.commit()
    db.refresh(tmpl)
    return EmailTemplateOut.model_validate(tmpl)


@router.get("/logs/{candidate_id}", response_model=list[EmailLogOut])
def get_email_logs(
    candidate_id: str,
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(EmailLog)
        .filter(EmailLog.candidate_id == candidate_id)
        .order_by(EmailLog.sent_at.desc())
        .all()
    )
    return [EmailLogOut.model_validate(l) for l in logs]

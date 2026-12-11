from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.config import settings
from app.db import get_db
from app.models import Candidate, Document, PortalSettings, SyncLog, User
from app.schemas import SyncLogOut, SyncStatusOut
from app.services.sync import sync_drive_to_db, sync_sheets_to_db

router = APIRouter(prefix="/sync", tags=["Sync"])


@router.post("/sheets", response_model=SyncLogOut)
def trigger_sheets_sync(
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    log_entry = sync_sheets_to_db(db)
    return SyncLogOut.model_validate(log_entry)


@router.post("/drive", response_model=SyncLogOut)
def trigger_drive_sync(
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    log_entry = sync_drive_to_db(db)
    return SyncLogOut.model_validate(log_entry)


@router.get("/status", response_model=SyncStatusOut)
def get_sync_status(
    _: User = Depends(require_admin()),
    db: Session = Depends(get_db),
):
    recent = db.query(SyncLog).order_by(SyncLog.ran_at.desc()).limit(15).all()
    last_sync_at = recent[0].ran_at if recent else None
    cfg = db.query(PortalSettings).filter(PortalSettings.id == 1).first()

    whatsapp_sheet_id = (cfg.sheet_id if cfg and cfg.sheet_id else settings.SHEET_ID).strip()
    whatsapp_drive_id = (
        cfg.drive_folder_id if cfg and cfg.drive_folder_id else settings.DRIVE_ROOT_FOLDER_ID
    ).strip()
    email_apps_sheet_id = (
        cfg.email_applications_sheet_id
        if cfg and cfg.email_applications_sheet_id
        else settings.EMAIL_APPLICATIONS_SHEET_ID
    ).strip()
    email_drive_id = (
        cfg.email_drive_folder_id
        if cfg and cfg.email_drive_folder_id
        else settings.EMAIL_DRIVE_ROOT_FOLDER_ID
    ).strip()

    google_ok = bool(settings.is_google_configured)
    return SyncStatusOut(
        last_sync_at=last_sync_at,
        sheets_connected=bool(google_ok and whatsapp_sheet_id),
        drive_connected=bool(google_ok and whatsapp_drive_id),
        whatsapp_drive_connected=bool(google_ok and whatsapp_drive_id),
        email_applications_connected=bool(google_ok and email_apps_sheet_id),
        email_drive_connected=bool(google_ok and email_drive_id),
        total_candidates=db.query(Candidate).count(),
        total_documents=db.query(Document).count(),
        recent_logs=[SyncLogOut.model_validate(r) for r in recent],
    )
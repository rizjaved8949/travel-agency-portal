from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import require_admin
from app.config import settings
from app.db import get_db
from app.models import Candidate, Document, SyncLog, User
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
    return SyncStatusOut(
        last_sync_at=last_sync_at,
        sheets_connected=bool(settings.is_google_configured and settings.SHEET_ID),
        drive_connected=bool(settings.is_google_configured and settings.DRIVE_ROOT_FOLDER_ID),
        total_candidates=db.query(Candidate).count(),
        total_documents=db.query(Document).count(),
        recent_logs=[SyncLogOut.model_validate(r) for r in recent],
    )

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(response: Response, db: Session = Depends(get_db)):
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    if not db_ok:
        response.status_code = 503

    sheets_ok = bool(settings.is_google_configured and settings.SHEET_ID)
    return {
        "ok": db_ok,
        "db": db_ok,
        "sheets": sheets_ok,
    }

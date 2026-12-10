import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.db import SessionLocal
from app.services.sync import sync_drive_to_db, sync_sheets_to_db

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def run_periodic_sync() -> None:
    """5-minute background sync job for Google Sheets and Google Drive."""
    db = SessionLocal()
    try:
        sync_sheets_to_db(db)
        sync_drive_to_db(db)
    except Exception as exc:
        logger.warning("Scheduled sync error: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(
        run_periodic_sync,
        "interval",
        minutes=max(1, settings.SYNC_INTERVAL_MINUTES),
        id="periodic_sheets_drive_sync",
        replace_existing=True,
    )
    scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)

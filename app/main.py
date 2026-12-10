import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.background import start_scheduler, stop_scheduler
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.routers import auth, candidates, documents, email, health, jobs, settings as settings_router, sync
from app.services.seed import ensure_seed_data
from app.whatsapp import config as whatsapp_config
from app.whatsapp import db as whatsapp_db
from app.whatsapp import reminders as whatsapp_reminders
from app.whatsapp import sheets as whatsapp_sheets
from app.whatsapp.routes import router as whatsapp_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.ENVIRONMENT == "production" and settings.DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("DATABASE_URL must point to a persistent PostgreSQL database in production")

    # Ensure schema exists in local dev / fresh DB and seed default templates/demo records
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()

    whatsapp_db.init()
    whatsapp_reminder_task = None
    run_background_jobs = settings.ENVIRONMENT != "test"
    if run_background_jobs:
        try:
            await asyncio.to_thread(whatsapp_sheets.ensure_tabs)
            logger.info("WhatsApp Google Sheet ready")
        except Exception:
            logger.exception(
                "WhatsApp Google Sheets initialization failed; check SHEET_ID and Google credentials"
            )
        if whatsapp_config.REMINDERS_ENABLED:
            whatsapp_reminder_task = asyncio.create_task(
                whatsapp_reminders.reminder_loop()
            )
        if settings.ENABLE_PERIODIC_SYNC:
            start_scheduler()

    try:
        yield
    finally:
        if whatsapp_reminder_task:
            whatsapp_reminder_task.cancel()
        whatsapp_db.engine.dispose()
        if run_background_jobs and settings.ENABLE_PERIODIC_SYNC:
            stop_scheduler()


app = FastAPI(
    title="Overseas Hiring Portal API (GlobalHire)",
    version="1.0.0",
    description="Travel agency portal and WhatsApp recruitment automation API.",
    lifespan=lifespan,
)

origins = [
    settings.FRONTEND_URL,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount health at root (/health for Render) and under /api/v1/health (per API spec)
app.include_router(health.router)
app.include_router(health.router, prefix="/api/v1")

# API v1 routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(candidates.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(email.router, prefix="/api/v1")
app.include_router(sync.router, prefix="/api/v1")
app.include_router(settings_router.router, prefix="/api/v1")
app.include_router(whatsapp_router)

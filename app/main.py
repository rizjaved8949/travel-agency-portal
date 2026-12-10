from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.background import start_scheduler, stop_scheduler
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.routers import auth, candidates, documents, email, health, jobs, settings as settings_router, sync
from app.services.seed import ensure_seed_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Ensure schema exists in local dev / fresh DB and seed default templates/demo records
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_seed_data(db)
    finally:
        db.close()

    if settings.ENVIRONMENT != "test" and settings.ENABLE_PERIODIC_SYNC:
        start_scheduler()
    yield
    if settings.ENVIRONMENT != "test" and settings.ENABLE_PERIODIC_SYNC:
        stop_scheduler()


app = FastAPI(
    title="Overseas Hiring Portal API (GlobalHire)",
    version="1.0.0",
    description="FastAPI command centre connecting WhatsApp bot Supabase DB, Google Sheets, Google Drive, and Email automation.",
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

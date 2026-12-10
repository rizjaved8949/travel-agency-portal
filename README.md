# Overseas Hiring Portal — Backend (`portal-backend/`)

Python FastAPI backend for the GlobalHire Overseas Hiring Portal. Connects the shared Supabase PostgreSQL database, Supabase Auth/Storage, WhatsApp Google Sheets and Drive sources, and SMTP/SendGrid notifications.

## Local Setup

1. Create and activate a Python 3.12+ virtual environment:
   ```bash
   cd portal-backend
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS/Linux:
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   > **Local Demo Mode:** If `DATABASE_URL` and `SUPABASE_URL` are omitted, the backend runs automatically with a local SQLite database (`portal_dev.db`) and seeds one agency admin account (`admin@globalhire.pk` / `admin123`). Candidate and staff records are managed by the admin and do not have portal login roles.
4. Run Alembic migrations (when using PostgreSQL or SQLite):
   ```bash
   alembic upgrade head
   ```
5. Start the API server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   Open Swagger docs at `http://localhost:8000/docs`.

   Supabase ES256 access tokens are verified using the project's public JWKS endpoint derived from `SUPABASE_URL`. `SUPABASE_JWT_SECRET` is only used for locally generated HS256 tokens; do not put the Supabase ECC key ID or API key there.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Production | Shared Supabase PostgreSQL connection string |
| `SUPABASE_URL` | Production | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Production | Supabase service-role key |
| `SUPABASE_JWT_SECRET` | Yes | JWT secret used to verify Supabase tokens |
| `SUPABASE_STORAGE_BUCKET` | Optional | Storage bucket name (`candidate-documents`) |
| `GOOGLE_OAUTH_CLIENT_ID` | Sync | OAuth client ID (reused from WhatsApp bot) |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Sync | OAuth client secret |
| `GOOGLE_OAUTH_REFRESH_TOKEN` | Sync | OAuth refresh token |
| `SHEET_ID` | Sync | WhatsApp automation spreadsheet containing `Candidates` and `Jobs` tabs |
| `EMAIL_SHEET_ID` | Email | Separate Email Automation Google Sheet ID (append-only) |
| `DRIVE_ROOT_FOLDER_ID` | Sync | Google Drive root folder ID |
| `ENABLE_PERIODIC_SYNC` | Optional | Defaults to `false`; enable only after manual sync is validated |
| `SYNC_INTERVAL_MINUTES` | Optional | Interval used when periodic sync is enabled |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `FROM_EMAIL` | Email | SMTP credentials |
| `SENDGRID_API_KEY` | Optional | Overrides SMTP when set |
| `AGENCY_NAME` | Optional | Agency display name |
| `FRONTEND_URL` | Yes | Allowed CORS origin (Vercel URL) |

## Deployment (Render)

1. Run `../supabase_migration.sql` in your Supabase SQL Editor. Existing candidate/staff account rows are retained with their role cleared, so they cannot sign in through this portal.
2. Connect the repository to Render using `render.yaml` (`overseas-portal-api`) as a Blueprint. Keep the service root directory at the repository root. If you already created a Web Service manually, update its dashboard settings to match this file: build with `python -m pip install -r requirements.txt && python -m alembic upgrade head` and start with `python -m uvicorn main:app --host 0.0.0.0 --port $PORT --workers 2`. Dashboard commands override `render.yaml`, so pushing a YAML change alone will not update manually configured commands.
3. Set all `sync: false` environment variables in the Render dashboard.
4. Render builds with `python -m pip install -r requirements.txt && python -m alembic upgrade head` and starts the API with `python -m uvicorn main:app --host 0.0.0.0 --port $PORT --workers 2`. The root `main.py` exposes the app for Render's `main:app` target, and invoking Uvicorn as a Python module avoids relying on its executable being on `PATH`. Render monitors `/health`. The WhatsApp sync is one-way into the portal, manual by default, and maps sheet headers rather than fixed column positions. CV links are saved as Drive-backed documents; text-based PDFs, DOCX files, and Google Docs are parsed locally to fill missing candidate fields. Scanned/image-only CVs remain linked but need manual review. Candidate and job edits in the portal are not written back to the WhatsApp sheet.

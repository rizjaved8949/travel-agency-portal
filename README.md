# Overseas Hiring Portal + WhatsApp Automation — Backend

Python FastAPI backend for the GlobalHire Overseas Hiring Portal and recruitment WhatsApp automation. Both features run in one service. They can retain their existing separate databases, while sharing the configured Google Sheet and Drive folder. The portal API remains under `/api/v1`; the Meta WhatsApp webhook remains at `/webhook`.

## Local Setup

1. Create and activate a Python 3.12+ virtual environment:
   ```bash
   cd travel-agency-portal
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
4. For a PostgreSQL database, run Alembic migrations:
   ```bash
   alembic upgrade head
   ```
   Local SQLite databases create their schema automatically when the app starts.
5. Start the API server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   Open Swagger docs at `http://localhost:8000/docs`.

   Supabase ES256 access tokens are verified using the project's public JWKS endpoint derived from `SUPABASE_URL`. `SUPABASE_JWT_SECRET` is only used for locally generated HS256 tokens; do not put the Supabase ECC key ID or API key there.

To run the WhatsApp flow simulator locally, configure the shared Google credentials and run `python -m app.whatsapp.simulate` from the repository root. It uses the configured Google Sheet and Drive, but intercepts outgoing WhatsApp messages.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Production | Portal database connection string |
| `WHATSAPP_DATABASE_URL` | WhatsApp | Existing WhatsApp database connection; defaults to `DATABASE_URL` if omitted |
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
| `WHATSAPP_AGENCY_NAME` | Optional | WhatsApp bot agency name; defaults to `AGENCY_NAME` |
| `FRONTEND_URL` | Yes | Allowed CORS origin (Vercel URL) |
| `WA_ACCESS_TOKEN` | WhatsApp | Meta WhatsApp Cloud API access token |
| `WA_PHONE_NUMBER_ID` | WhatsApp | Meta phone number ID |
| `WA_VERIFY_TOKEN` | WhatsApp | Webhook verification token |
| `WA_APP_SECRET` | WhatsApp | Meta app secret used to validate webhook signatures |
| `STAFF_NOTIFY_NUMBER` | Optional | Staff WhatsApp number for bot alerts |
| `REMINDERS_ENABLED` | Optional | Enable WhatsApp application reminders |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Optional | Service-account JSON (alternative to OAuth credentials) |

## Deployment (Render)

1. Push this repository to GitHub and create a Render Blueprint from `render.yaml`. It builds the root `Dockerfile` and runs `python -m alembic upgrade head` as a pre-deploy command on the Starter plan. Set `DATABASE_URL` to a persistent PostgreSQL connection string. The WhatsApp bot uses that database by default; set `WHATSAPP_DATABASE_URL` manually in Render only if the bot has a separate PostgreSQL database. A stale SQLite value is ignored in production. The WhatsApp session tables are created at startup.
2. Fill in the required portal, Google, and WhatsApp credentials in Render's Environment page. Set `FRONTEND_URL` to your deployed frontend origin. If using Supabase Auth/Storage, confirm the `candidate-documents` storage bucket exists. Do not put credentials in the Docker image or Git. The service runs one Uvicorn worker on Render's `PORT` and exposes `/health`.
3. For an existing manually configured Render service, select **Docker** and this root `Dockerfile`, set the pre-deploy command to `python -m alembic upgrade head`, and remove any old start-command override. Dashboard settings can override the Blueprint. Render's pre-deploy command is available on paid plans such as Starter.
4. Keep the service at **one worker**: the WhatsApp flow uses in-process message locks and reminder scheduling. Configure Meta's webhook callback as `https://<your-service>.onrender.com/webhook`, using `WA_VERIFY_TOKEN`; subscribe to `messages` (and `smb_message_echoes` if using Coexistence). Render monitors `/health`.

5. After verifying both the portal and WhatsApp webhook on the combined service, disable the old WhatsApp web service but keep its database if it is still used by `WHATSAPP_DATABASE_URL`.

Configure Supabase Storage for production document uploads. Production rejects uploads if storage is missing or fails, because the container filesystem does not survive a redeploy. Production startup also rejects a SQLite `DATABASE_URL`.

Google Sheets remains the candidate/job source for the bot, while the portal's existing sync remains one-way and manual by default. CV links are saved as Drive-backed documents; text-based PDFs, DOCX files, and Google Docs are parsed locally to fill missing candidate fields. Scanned/image-only CVs remain linked but need manual review. Candidate and job edits in the portal are not written back to the WhatsApp sheet.

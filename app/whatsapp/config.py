import os
import logging
from dotenv import load_dotenv

load_dotenv()


def _e(key, default=""):
    return os.getenv(key, default).strip()


AGENCY_NAME = _e("WHATSAPP_AGENCY_NAME", _e("AGENCY_NAME", "our agency"))
STAFF_NOTIFY_NUMBER = _e("STAFF_NOTIFY_NUMBER")
HANDOFF_HOURS = float(_e("HANDOFF_HOURS", "12"))
FINALIZE_DELAY = int(_e("FINALIZE_DELAY_SECONDS", "20"))
REMINDERS_ENABLED = _e("REMINDERS_ENABLED", "true").lower() == "true"
REMINDER_AFTER_MIN = int(_e("REMINDER_AFTER_MIN", "120"))

WA_ACCESS_TOKEN = _e("WA_ACCESS_TOKEN")
WA_PHONE_NUMBER_ID = _e("WA_PHONE_NUMBER_ID")
WA_VERIFY_TOKEN = _e("WA_VERIFY_TOKEN")
WA_APP_SECRET = _e("WA_APP_SECRET")
GRAPH_VERSION = _e("GRAPH_VERSION", "v21.0")

def _database_url():
    portal_url = _e("DATABASE_URL", "sqlite:///./portal_dev.db")
    whatsapp_url = _e("WHATSAPP_DATABASE_URL")
    if (_e("ENVIRONMENT").lower() == "production" or _e("RENDER") == "true") and whatsapp_url.startswith("sqlite"):
        logging.getLogger(__name__).warning(
            "Ignoring SQLite WHATSAPP_DATABASE_URL in production; using DATABASE_URL"
        )
        return portal_url
    return whatsapp_url or portal_url


DATABASE_URL = _database_url()

SHEET_ID = _e("SHEET_ID")
DRIVE_ROOT_FOLDER_ID = _e("DRIVE_ROOT_FOLDER_ID")
TAB_CANDIDATES = _e("SHEET_TAB_CANDIDATES", "Candidates")
TAB_JOBS = _e("SHEET_TAB_JOBS", "Jobs")
TAB_FAQ = _e("SHEET_TAB_FAQ", "FAQ")

GOOGLE_SA_JSON = _e("GOOGLE_SERVICE_ACCOUNT_JSON")
OAUTH_CLIENT_ID = _e("GOOGLE_OAUTH_CLIENT_ID")
OAUTH_CLIENT_SECRET = _e("GOOGLE_OAUTH_CLIENT_SECRET")
OAUTH_REFRESH_TOKEN = _e("GOOGLE_OAUTH_REFRESH_TOKEN")

ANTHROPIC_API_KEY = _e("ANTHROPIC_API_KEY")
FAQ_MODEL = _e("FAQ_MODEL", "claude-sonnet-5-5")

TEST_MODE = _e("TEST_MODE", "false").lower() == "true"

OPENROUTER_API_KEY = _e("OPENROUTER_API_KEY")
OPENROUTER_MODEL = _e("OPENROUTER_MODEL", "openrouter/free")

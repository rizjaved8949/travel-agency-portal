from functools import lru_cache
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


@lru_cache(maxsize=1)
def get_google_credentials() -> Optional[Credentials]:
    """Build OAuth2 credentials using the WhatsApp bot's refresh token env vars."""
    if not settings.is_google_configured:
        return None
    creds = Credentials(
        token=None,
        refresh_token=settings.GOOGLE_OAUTH_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_OAUTH_CLIENT_ID,
        client_secret=settings.GOOGLE_OAUTH_CLIENT_SECRET,
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def get_sheets_service():
    creds = get_google_credentials()
    if not creds:
        return None
    return build("sheets", "v4", credentials=creds, cache_discovery=False)


def get_drive_service():
    creds = get_google_credentials()
    if not creds:
        return None
    return build("drive", "v3", credentials=creds, cache_discovery=False)

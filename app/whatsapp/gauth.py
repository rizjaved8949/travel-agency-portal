import base64
import json
from functools import lru_cache

from google.oauth2 import service_account
from google.oauth2.credentials import Credentials

from . import config as cfg

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


@lru_cache(maxsize=1)
def get_credentials():
    raw = cfg.GOOGLE_SA_JSON
    if raw:
        if not raw.lstrip().startswith("{"):
            raw = base64.b64decode(raw).decode("utf-8")
        info = json.loads(raw)
        return service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    if cfg.OAUTH_REFRESH_TOKEN:
        return Credentials(
            token=None,
            refresh_token=cfg.OAUTH_REFRESH_TOKEN,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=cfg.OAUTH_CLIENT_ID,
            client_secret=cfg.OAUTH_CLIENT_SECRET,
            scopes=SCOPES,
        )
    raise RuntimeError(
        "No Google credentials. Set GOOGLE_SERVICE_ACCOUNT_JSON or the GOOGLE_OAUTH_* variables."
    )

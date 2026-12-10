"""
One-time helper for PERSONAL Gmail accounts.
1. Google Cloud Console -> APIs & Services -> Credentials -> Create OAuth client ID (Desktop app).
2. Download the JSON as client_secret.json into the repository root.
3. pip install google-auth-oauthlib  &&  python scripts/get_oauth_token.py
4. Copy the printed values into your environment variables.
Tip: set the OAuth consent screen to "In production" so the refresh token does not expire after 7 days.
"""
import json
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/spreadsheets"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
with open("client_secret.json") as f:
    c = json.load(f)
c = c.get("installed") or c.get("web")
print("\nGOOGLE_OAUTH_CLIENT_ID=" + c["client_id"])
print("GOOGLE_OAUTH_CLIENT_SECRET=" + c["client_secret"])
print("GOOGLE_OAUTH_REFRESH_TOKEN=" + creds.refresh_token)

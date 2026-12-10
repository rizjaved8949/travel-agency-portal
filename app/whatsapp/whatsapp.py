import logging

import httpx

from . import config as cfg
from . import db

log = logging.getLogger("whatsapp")
BASE = f"https://graph.facebook.com/{cfg.GRAPH_VERSION}"
_client = None


def _c() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=60)
    return _client


def _headers():
    return {"Authorization": f"Bearer {cfg.WA_ACCESS_TOKEN}"}


async def send_text(to: str, body: str):
    if cfg.TEST_MODE:
        print(f"\nBOT> {body}\n")
        return "test"
    payload = {"messaging_product": "whatsapp", "to": to, "type": "text",
               "text": {"body": body[:4000], "preview_url": False}}
    r = await _c().post(f"{BASE}/{cfg.WA_PHONE_NUMBER_ID}/messages", json=payload, headers=_headers())
    if r.status_code >= 300:
        log.error("send_text failed %s: %s", r.status_code, r.text)
        return None
    try:
        mid = r.json()["messages"][0]["id"]
        db.mark_processed(mid)  # remember our own ids so echo webhooks can be ignored
        return mid
    except Exception:
        return None


async def mark_read(message_id: str):
    try:
        await _c().post(
            f"{BASE}/{cfg.WA_PHONE_NUMBER_ID}/messages",
            json={"messaging_product": "whatsapp", "status": "read", "message_id": message_id},
            headers=_headers(),
        )
    except Exception:
        pass


async def download_media(media_id: str):
    """Returns (bytes, mime_type)."""
    if cfg.TEST_MODE and media_id.startswith("test_"):
        return b"simulated file " + media_id.encode(), "application/pdf"
    r = await _c().get(f"{BASE}/{media_id}", headers=_headers())
    r.raise_for_status()
    info = r.json()
    f = await _c().get(info["url"], headers=_headers())
    f.raise_for_status()
    return f.content, info.get("mime_type", f.headers.get("content-type", ""))

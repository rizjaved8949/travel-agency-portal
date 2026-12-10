import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from . import config as cfg
from . import flow

log = logging.getLogger("whatsapp.main")
router = APIRouter(tags=["WhatsApp"])


@router.get("/webhook")
async def verify(
    mode: str = Query(None, alias="hub.mode"),
    token: str = Query(None, alias="hub.verify_token"),
    challenge: str = Query(None, alias="hub.challenge"),
):
    if mode == "subscribe" and token == cfg.WA_VERIFY_TOKEN:
        return PlainTextResponse(challenge or "")
    raise HTTPException(403, "Verification failed")


def _signature_ok(raw: bytes, header: str) -> bool:
    if not cfg.WA_APP_SECRET:
        return True
    expected = "sha256=" + hmac.new(
        cfg.WA_APP_SECRET.encode(), raw, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, header or "")


@router.post("/webhook")
async def webhook(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    if not _signature_ok(raw, request.headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(403, "Bad signature")
    try:
        payload = json.loads(raw)
    except Exception:
        return {"status": "ignored"}

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            field, value = change.get("field"), change.get("value", {})
            if field == "messages":
                names = {
                    contact.get("wa_id"): contact.get("profile", {}).get("name", "")
                    for contact in value.get("contacts", [])
                }
                for message in value.get("messages", []):
                    bg.add_task(
                        flow.handle_message,
                        message,
                        names.get(message.get("from"), ""),
                    )
            elif field == "smb_message_echoes":
                for echo in value.get("message_echoes", []):
                    bg.add_task(flow.handle_echo, echo)
    return {"status": "ok"}

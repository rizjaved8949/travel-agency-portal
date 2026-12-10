import asyncio
import logging
import time

from . import config as cfg
from . import db, flow
from .i18n import t

log = logging.getLogger("reminders")


async def reminder_loop():
    while True:
        await asyncio.sleep(600)
        try:
            await run_once()
            db.purge_old()
        except Exception:
            log.exception("reminder loop error")


async def run_once():
    now = time.time()
    for s in db.all_active():
        idle = now - s.last_user_ts
        # WhatsApp only allows free-form messages within 24h of the customer's last message
        if idle > 23 * 3600 or s.reminders >= 2 or s.handoff_until > now:
            continue
        if idle < cfg.REMINDER_AFTER_MIN * 60 * (s.reminders + 1):
            continue
        async with flow.lock(s.phone):
            sess = db.load(s.phone)
            if sess.state in ("NEW", "DONE") or sess.reminders >= 2:
                continue
            if sess.state == "DOCS":
                if sess.data.get("files_sent", 0) > 0:
                    await flow.finalize(sess.phone)  # recovers from a restart during the debounce
                    continue
                await flow.say(sess.phone, t("docs_reminder", sess.lang))
            else:
                prompt = await flow.prompt_for(sess)
                await flow.say(sess.phone, t("form_reminder", sess.lang, prompt=prompt))
            sess = db.load(s.phone)
            sess.reminders += 1
            db.save(sess)

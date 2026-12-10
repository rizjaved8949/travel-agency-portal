import asyncio
import csv
import logging
import os
import re
import time
from difflib import SequenceMatcher

import httpx

from . import config as cfg
from . import sheets

log = logging.getLogger("faq")
_cache = {"ts": 0, "rows": []}
STOP = {"the", "a", "an", "is", "are", "to", "of", "for", "in", "on", "and", "i", "me", "my", "do", "does",
        "hai", "hain", "ka", "ki", "ke", "ko", "se", "me", "mein", "aur", "kya", "kia", "ho", "to"}
LOCAL_CSV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "faq.csv"
)
STRONG_MATCH = 0.8   # above this we answer straight from the FAQ and save an LLM request


def _local_rows():
    if not os.path.exists(LOCAL_CSV):
        return []
    with open(LOCAL_CSV, newline="", encoding="utf-8-sig") as f:
        return [(r[0], r[1]) for r in csv.reader(f) if len(r) >= 2 and r[0].strip().lower() != "question"]


async def _rows():
    if time.time() - _cache["ts"] < 300 and _cache["rows"]:
        return _cache["rows"]
    rows = list(_local_rows())
    try:
        rows += await asyncio.to_thread(sheets.get_faq_rows)
    except Exception:
        log.exception("Could not load FAQ sheet")
    _cache.update(ts=time.time(), rows=rows)
    return rows


def _tokens(s):
    return {w for w in re.findall(r"\w+", s.lower()) if w not in STOP}


def _fuzzy(question, rows):
    """Returns (score, answer) of the best FAQ match."""
    qt, best, best_a = _tokens(question), 0.0, None
    for q, a in rows:
        t = _tokens(q)
        jac = len(qt & t) / max(len(qt | t), 1)
        ratio = SequenceMatcher(None, question.lower(), q.lower()).ratio()
        score = max(ratio, jac * 1.3)
        if score > best:
            best, best_a = score, a
    return best, best_a


def _system_prompt(rows):
    kb = "\n\n".join(f"Q: {q}\nA: {a}" for q, a in rows)[:40000]
    return (
        f"You are the WhatsApp assistant of {cfg.AGENCY_NAME}, an overseas employment / travel agency in Pakistan. "
        "Answer ONLY from the FAQ below. Reply in the same language and script as the user "
        "(English, Urdu script, or Roman Urdu). Keep it short and WhatsApp-friendly (max 4 sentences). "
        "Never invent fees, salaries, visa guarantees, dates or promises. "
        "If the FAQ does not cover the question, reply with exactly: NO_ANSWER\n\nFAQ:\n" + kb
    )


def _clean(text):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    return None if (not text or "NO_ANSWER" in text) else text


async def _openrouter(question, rows):
    headers = {"Authorization": f"Bearer {cfg.OPENROUTER_API_KEY}", "X-Title": cfg.AGENCY_NAME}
    body = {
        "model": cfg.OPENROUTER_MODEL,
        "messages": [{"role": "system", "content": _system_prompt(rows)},
                     {"role": "user", "content": question}],
        "max_tokens": 400,
        "temperature": 0.2,
    }
    async with httpx.AsyncClient(timeout=45) as c:
        r = await c.post("https://openrouter.ai/api/v1/chat/completions", json=body, headers=headers)
    if r.status_code >= 300:
        raise RuntimeError(f"OpenRouter {r.status_code}: {r.text[:200]}")
    return _clean(r.json()["choices"][0]["message"].get("content"))


async def _anthropic(question, rows):
    import anthropic
    client = anthropic.AsyncAnthropic(api_key=cfg.ANTHROPIC_API_KEY)
    resp = await client.messages.create(model=cfg.FAQ_MODEL, max_tokens=500, system=_system_prompt(rows),
                                        messages=[{"role": "user", "content": question}])
    return _clean(resp.content[0].text)


async def answer(question: str, lang: str = "en"):
    rows = await _rows()
    if not rows:
        return None
    score, best = _fuzzy(question, rows)
    if score >= STRONG_MATCH:
        return best
    try:
        if cfg.OPENROUTER_API_KEY:
            return await _openrouter(question, rows)
        if cfg.ANTHROPIC_API_KEY:
            return await _anthropic(question, rows)
    except Exception:
        log.exception("LLM FAQ failed, using fuzzy match")
        return best if score >= 0.5 else None
    return best if score >= 0.5 else None

import asyncio
import logging
import mimetypes
import re
import time
from datetime import date
from difflib import SequenceMatcher

from . import config as cfg
from . import db, drive, faq, sheets
from . import whatsapp as wa
from .i18n import detect_lang, t

log = logging.getLogger("flow")

ORDER = ["JOB", "NAME", "FATHER", "DOB", "CNIC", "PASSPORT", "GULF", "PK", "DEGREE", "EMAIL"]
PROMPT_KEY = {"NAME": "ask_name", "FATHER": "ask_father", "DOB": "ask_dob", "CNIC": "ask_cnic",
              "PASSPORT": "ask_passport", "GULF": "ask_gulf", "PK": "ask_pk",
              "DEGREE": "ask_degree", "EMAIL": "ask_email"}

AGENT_WORDS = {"agent", "staff", "human", "representative", "insaan", "insan", "ایجنٹ", "اسٹاف"}
BOT_WORDS = {"bot", "assistant", "بوٹ"}
RESTART_WORDS = {"apply", "restart", "reset", "start over", "new application", "dobara", "shuru", "اپلائی"}
DONE_WORDS = {"done", "finish", "finished", "complete", "completed", "bas", "bus", "ho gaya", "hogaya",
              "ho gya", "khatam", "ok done", "sent", "بس", "ہو گیا", "ہوگیا", "مکمل"}
SKIP_WORDS = {"skip", "none", "no", "nil", "nahi", "nahin", "nai", "n/a", "na", "-", "نہیں", "کوئی نہیں"}
Q_WORDS = {"what", "how", "when", "where", "why", "which", "who", "kya", "kia", "kaise", "kese", "kab",
           "kahan", "kitna", "kitni", "kitne", "kon", "kaun", "kyun", "کیا", "کب", "کیسے", "کہاں",
           "کتنا", "کتنی", "کون", "کیوں"}

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_locks = {}
_final_tasks = {}
_jobs_cache = {"ts": 0, "jobs": []}


def lock(phone):
    return _locks.setdefault(phone, asyncio.Lock())


def norm(s):
    return re.sub(r"\s+", " ", (s or "").translate(_AR_DIGITS)).strip()


def low(s):
    return norm(s).lower().strip(" .!۔")


def is_skip(s):
    return low(s) in SKIP_WORDS


def looks_like_question(text):
    if "?" in text or "؟" in text:
        return True
    w = low(text).split()
    return len(w) >= 3 and w[0] in Q_WORDS


async def say(phone, text):
    await wa.send_text(phone, text)


# ------------------------------------------------------------------ validation
def calc_age(dob: date):
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def parse_dob(text):
    nums = re.findall(r"\d+", norm(text))
    if len(nums) != 3:
        return None
    a, b, c = nums
    try:
        if len(a) == 4:
            y, mo, d = int(a), int(b), int(c)
        else:
            d, mo, y = int(a), int(b), int(c)
            if y < 100:
                y += 1900 if y > 30 else 2000
        dob = date(y, mo, d)
    except ValueError:
        return None
    age = calc_age(dob)
    if age < 16 or age > 70:
        return None
    return dob.strftime("%d-%m-%Y"), age


def parse_cnic(text):
    d = re.sub(r"\D", "", norm(text))
    return f"{d[:5]}-{d[5:12]}-{d[12]}" if len(d) == 13 else None


def parse_passport(text):
    if is_skip(text):
        return "Not provided"
    p = re.sub(r"[\s-]", "", norm(text)).upper()
    return p if re.fullmatch(r"[A-Z0-9]{6,9}", p) and re.search(r"\d", p) else None


# ------------------------------------------------------------------ jobs
async def get_jobs():
    if time.time() - _jobs_cache["ts"] > 60:
        try:
            _jobs_cache["jobs"] = await asyncio.to_thread(sheets.get_jobs)
            _jobs_cache["ts"] = time.time()
        except Exception:
            log.exception("jobs load failed")
    return _jobs_cache["jobs"]


def format_jobs(jobs):
    lines = []
    for i, j in enumerate(jobs, 1):
        extra = " - ".join(x for x in (j["company"], j["country"]) if x)
        lines.append(f"{i}. {j['position']}" + (f" ({extra})" if extra else ""))
    return "\n".join(lines)


def match_job(text, jobs):
    v = low(text)
    if v.isdigit() and 1 <= int(v) <= len(jobs):
        return jobs[int(v) - 1]
    for j in jobs:
        if j["job_id"] and v == j["job_id"].lower():
            return j
    best, best_j = 0, None
    for j in jobs:
        label = f"{j['position']} {j['company']}".lower()
        score = 1.0 if v and v in label else SequenceMatcher(None, v, j["position"].lower()).ratio()
        if score > best:
            best, best_j = score, j
    return best_j if best >= 0.6 else None


async def prompt_for(sess):
    if sess.state == "JOB":
        jobs = await get_jobs()
        if jobs:
            return t("ask_job", sess.lang, jobs=format_jobs(jobs))
        return t("ask_job_free", sess.lang)
    if sess.state == "DOCS":
        return t("ask_docs", sess.lang)
    return t(PROMPT_KEY[sess.state], sess.lang)


# ------------------------------------------------------------------ message extraction
def extract(msg):
    """Returns (text, media_dict_or_None, kind)."""
    typ = msg.get("type")
    if typ == "text":
        return msg["text"]["body"], None, "text"
    if typ == "button":
        return msg["button"].get("text", ""), None, "text"
    if typ == "interactive":
        i = msg["interactive"]
        r = i.get("button_reply") or i.get("list_reply") or {}
        return r.get("title", ""), None, "text"
    if typ in ("image", "document"):
        m = msg[typ]
        return "", {"id": m["id"], "mime": m.get("mime_type", ""), "filename": m.get("filename", ""),
                    "caption": m.get("caption", ""), "kind": typ}, typ
    if typ == "audio":
        return "", None, "audio"
    if typ == "video":
        return "", None, "video"
    return "", None, "other"


# ------------------------------------------------------------------ main entry
async def handle_message(msg, profile_name=""):
    phone, mid = msg.get("from"), msg.get("id")
    if not phone or not mid:
        return
    if not db.mark_processed(mid):
        return
    try:
        async with lock(phone):
            await _handle(phone, msg, profile_name)
    except Exception:
        log.exception("handler failed for %s", phone)


async def handle_echo(echo):
    """Staff replied from the WhatsApp Business app (Coexistence) -> pause the bot for that customer."""
    if db.was_seen(echo.get("id", "")):
        return
    customer = echo.get("to")
    if not customer:
        return
    async with lock(customer):
        sess = db.load(customer)
        sess.handoff_until = time.time() + cfg.HANDOFF_HOURS * 3600
        db.save(sess)


async def _handle(phone, msg, profile_name):
    text, media, kind = extract(msg)
    sess = db.load(phone)
    now = time.time()
    sess.last_user_ts, sess.reminders = now, 0

    new_lang = detect_lang(text)
    if new_lang and (sess.state == "NEW" or len(text.split()) >= 3):
        sess.lang = new_lang
    L = sess.lang
    d = sess.data
    lt = low(text)

    # human handoff window
    if sess.handoff_until > now:
        if lt in BOT_WORDS:
            sess.handoff_until = 0
            db.save(sess)
            await say(phone, t("bot_back", L))
        else:
            db.save(sess)
        return

    if lt in AGENT_WORDS:
        await start_handoff(sess, profile_name, "Customer asked for staff")
        return

    if sess.state != "NEW" and lt in RESTART_WORDS:
        keep = {"lang": sess.lang}
        sess.data, sess.state = {}, "JOB"
        db.save(sess)
        await say(phone, t("restart", keep["lang"]))
        await say(phone, await prompt_for(sess))
        return

    # first contact
    if sess.state == "NEW":
        sess.state = "JOB"
        if media:
            d.setdefault("pending_media", []).append(media)
        db.save(sess)
        await say(phone, t("greet", L, agency=cfg.AGENCY_NAME))
        await say(phone, await prompt_for(sess))
        return

    if kind == "audio":
        await say(phone, t("voice_note", L))
        db.save(sess)
        return
    if kind == "video":
        await say(phone, t("unsupported_media", L))
        db.save(sess)
        return
    if kind == "other" or (not text and not media):
        db.save(sess)
        return

    if media:
        if sess.state in ("DOCS", "DONE"):
            await handle_docs_media(sess, media)
        else:
            d.setdefault("pending_media", []).append(media)
            if now - d.get("media_ack_ts", 0) > 60:
                d["media_ack_ts"] = now
                await say(phone, t("media_early", L))
            db.save(sess)
        return

    # ---- text only from here
    if sess.state == "DOCS":
        await handle_docs_text(sess, text, profile_name)
    elif sess.state == "DONE":
        await handle_done_text(sess, text, profile_name)
    else:
        await handle_form_text(sess, text, profile_name)


# ------------------------------------------------------------------ handoff / staff alerts
async def notify_staff(text):
    if cfg.STAFF_NOTIFY_NUMBER:
        try:
            await wa.send_text(cfg.STAFF_NOTIFY_NUMBER, text)
        except Exception:
            log.exception("staff notify failed")


async def start_handoff(sess, profile_name, reason):
    sess.handoff_until = time.time() + cfg.HANDOFF_HOURS * 3600
    db.save(sess)
    await say(sess.phone, t("handoff", sess.lang))
    await notify_staff(f"🔔 {reason}\n{profile_name or ''} +{sess.phone}")


async def answer_question(sess, text, profile_name):
    ans = await faq.answer(text, sess.lang)
    if ans:
        await say(sess.phone, ans)
        return True
    await say(sess.phone, t("faq_fallback", sess.lang))
    await notify_staff(f"❓ Unanswered question from {profile_name or ''} +{sess.phone}:\n{text}")
    return False


# ------------------------------------------------------------------ form collection
async def handle_form_text(sess, text, profile_name):
    L, d, phone = sess.lang, sess.data, sess.phone
    if looks_like_question(text):
        await answer_question(sess, text, profile_name)
        await say(phone, await prompt_for(sess))
        db.save(sess)
        return

    s, v = sess.state, norm(text)
    err = None
    if s == "JOB":
        jobs = await get_jobs()
        if jobs:
            job = match_job(v, jobs)
            if not job:
                err = "job_invalid"
            else:
                d.update(job_id=job["job_id"], company=job["company"],
                         position=job["position"], country=job["country"])
        else:
            d["position"] = v[:100]
    elif s == "NAME":
        if 3 <= len(v) <= 60 and re.fullmatch(r"[^\W\d_]+(?:[ .'\-][^\W\d_]+)*", v):
            d["name"] = v.title() if v.isascii() else v
        else:
            err = "name_invalid"
    elif s == "FATHER":
        if 2 <= len(v) <= 60 and re.fullmatch(r"[^\W\d_]+(?:[ .'\-][^\W\d_]+)*", v):
            d["father_name"] = v.title() if v.isascii() else v
        else:
            err = "name_invalid"
    elif s == "DOB":
        r = parse_dob(v)
        if r:
            d["dob"], d["age"] = r
        else:
            err = "dob_invalid"
    elif s == "CNIC":
        c = parse_cnic(v)
        if c:
            d["cnic"] = c
        else:
            err = "cnic_invalid"
    elif s == "PASSPORT":
        p = parse_passport(v)
        if p:
            d["passport"] = p
        else:
            err = "passport_invalid"
    elif s == "GULF":
        d["gulf_exp"] = "None" if is_skip(v) else v[:200]
    elif s == "PK":
        d["pk_exp"] = "None" if is_skip(v) else v[:200]
    elif s == "DEGREE":
        if len(v) >= 2:
            d["degree"] = v[:100]
        else:
            err = "name_invalid"
    elif s == "EMAIL":
        if is_skip(v):
            d["email"] = ""
        elif re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            d["email"] = v.lower()
        else:
            err = "email_invalid"

    if err:
        await say(phone, t(err, L))
        db.save(sess)
        return

    if s == "EMAIL":
        await begin_docs(sess)
        return
    sess.state = ORDER[ORDER.index(s) + 1]
    db.save(sess)
    await say(phone, await prompt_for(sess))


# ------------------------------------------------------------------ sheet + drive
def _record(sess, status):
    d = sess.data
    return {
        "name": d.get("name"), "father_name": d.get("father_name"), "dob": d.get("dob"), "age": d.get("age"),
        "cnic": d.get("cnic"), "passport": d.get("passport"), "gulf_exp": d.get("gulf_exp"),
        "pk_exp": d.get("pk_exp"), "degree": d.get("degree"), "position": d.get("position"),
        "contact": "+" + sess.phone, "email": d.get("email"), "folder_link": d.get("folder_link"),
        "zip_link": d.get("zip_link"), "status": status, "company": d.get("company"),
        "job_id": d.get("job_id"), "country": d.get("country"), "docs_count": d.get("docs_count"),
    }


async def save_row(sess, status):
    d = sess.data
    res = await asyncio.to_thread(sheets.upsert_candidate, _record(sess, status))
    d["sr_no"] = res["sr_no"]
    if res["existing"] and res["folder_link"] and not d.get("folder_id"):
        fid = drive.extract_folder_id(res["folder_link"])
        if fid:
            d["folder_id"], d["folder_link"] = fid, res["folder_link"]
    return res


def _safe(s):
    return re.sub(r"[^\w\-]+", "_", s or "", flags=re.UNICODE).strip("_")[:40]


async def ensure_folder(sess):
    d = sess.data
    if d.get("folder_id"):
        return
    cnic = re.sub(r"\D", "", d.get("cnic", ""))
    name = f"{int(d['sr_no']):04d}_{_safe(d.get('name'))}_{cnic}"
    d["folder_name"] = name
    d["folder_id"] = await asyncio.to_thread(drive.get_or_create_folder, name)
    d["folder_link"] = drive.folder_url(d["folder_id"])


def _file_name(n, m):
    stem = m.get("filename") or m.get("caption") or m.get("kind", "file")
    base, dot, ext = stem.rpartition(".")
    if not dot or len(ext) > 5:
        base, ext = stem, ""
    else:
        ext = "." + ext
    if not ext:
        guess = mimetypes.guess_extension((m.get("mime") or "").split(";")[0]) or ""
        ext = ".jpg" if guess in (".jpe", ".jpeg") else guess
    return f"{n:02d}_{_safe(base) or 'file'}{ext}"


async def store_media(sess, m):
    d = sess.data
    data, mime = await wa.download_media(m["id"])
    d["files_sent"] = d.get("files_sent", 0) + 1
    name = _file_name(d["files_sent"], {**m, "mime": m.get("mime") or mime})
    await asyncio.to_thread(drive.upload_bytes, d["folder_id"], name, data, m.get("mime") or mime)


async def begin_docs(sess):
    d = sess.data
    sess.state = "DOCS"
    d["docs_nag"] = 0
    await save_row(sess, "Docs Pending")
    await ensure_folder(sess)
    await save_row(sess, "Docs Pending")
    pending = d.pop("pending_media", [])
    for m in pending:
        try:
            await store_media(sess, m)
        except Exception:
            log.exception("stashed media failed")
    db.save(sess)
    await say(sess.phone, t("ask_docs", sess.lang))
    if pending:
        schedule_finalize(sess.phone)


async def handle_docs_media(sess, m):
    d = sess.data
    if not d.get("folder_id"):
        await ensure_folder(sess)
    try:
        await store_media(sess, m)
    except Exception:
        log.exception("media store failed")
        db.save(sess)
        return
    db.save(sess)
    schedule_finalize(sess.phone)


async def handle_docs_text(sess, text, profile_name):
    d, L = sess.data, sess.lang
    lt = low(text)
    if lt in DONE_WORDS or is_skip(text):
        has_files = d.get("files_sent", 0) > 0
        if not has_files and d.get("docs_nag", 0) < 2:
            d["docs_nag"] = d.get("docs_nag", 0) + 1
            db.save(sess)
            await say(sess.phone, t("docs_nag", L))
            return
        await finalize(sess.phone)
        return
    if looks_like_question(text):
        await answer_question(sess, text, profile_name)
        await say(sess.phone, t("docs_hint", L))
    else:
        await say(sess.phone, t("docs_hint", L))
    db.save(sess)


async def handle_done_text(sess, text, profile_name):
    if looks_like_question(text):
        await answer_question(sess, text, profile_name)
    else:
        await say(sess.phone, t("done_idle", sess.lang, ref=sess.data.get("sr_no", "")))
    db.save(sess)


# ------------------------------------------------------------------ finalize (zip + sheet update)
def schedule_finalize(phone):
    old = _final_tasks.get(phone)
    if old and not old.done():
        old.cancel()
    _final_tasks[phone] = asyncio.create_task(_finalize_later(phone))


async def _finalize_later(phone):
    try:
        await asyncio.sleep(cfg.FINALIZE_DELAY)
        async with lock(phone):
            await finalize(phone)
    except asyncio.CancelledError:
        pass
    except Exception:
        log.exception("finalize failed for %s", phone)


async def finalize(phone):
    """Caller must hold lock(phone)."""
    sess = db.load(phone)
    d, L = sess.data, sess.lang
    if not d.get("folder_id"):
        return
    zip_name = f"{d.get('folder_name') or d['folder_id']}.zip"
    files = await asyncio.to_thread(drive.list_files, d["folder_id"], zip_name)
    n = len(files)
    if n > 1:
        d["zip_link"] = await asyncio.to_thread(drive.make_zip, d["folder_id"], zip_name)
    d["docs_count"] = n
    status = "Complete" if n > 0 else "Docs Pending"
    res = await save_row(sess, status)
    ref = res["sr_no"]
    first_time = not d.get("completed_once")
    d["completed_once"] = True
    sess.state = "DONE"
    db.save(sess)

    if n == 0:
        await say(phone, t("done_pending", L, ref=ref))
    elif first_time:
        await say(phone, t("done", L, name=d.get("name", ""), ref=ref, position=d.get("position", ""), n=n))
        await notify_staff(f"✅ New application #{ref}: {d.get('name')} - {d.get('position')} (+{phone}), {n} file(s)")
    else:
        await say(phone, t("files_added", L, n=n))

import json
import time
from dataclasses import dataclass, field

from sqlalchemy import Column, Float, Integer, String, Text, create_engine, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import declarative_base, sessionmaker

from . import config as cfg

url = cfg.DATABASE_URL
if url.startswith("postgres://"):
    url = url.replace("postgres://", "postgresql+psycopg2://", 1)
elif url.startswith("postgresql://"):
    url = url.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
Base = declarative_base()


class SessionRow(Base):
    __tablename__ = "sessions"
    phone = Column(String(32), primary_key=True)
    state = Column(String(16), default="NEW")
    lang = Column(String(4), default="en")
    data = Column(Text, default="{}")
    handoff_until = Column(Float, default=0)
    last_user_ts = Column(Float, default=0)
    reminders = Column(Integer, default=0)


class Processed(Base):
    __tablename__ = "processed"
    msg_id = Column(String(128), primary_key=True)
    ts = Column(Float, default=time.time)


@dataclass
class Sess:
    phone: str
    state: str = "NEW"
    lang: str = "en"
    data: dict = field(default_factory=dict)
    handoff_until: float = 0
    last_user_ts: float = 0
    reminders: int = 0


def init():
    Base.metadata.create_all(engine)


def _to_sess(r: SessionRow) -> Sess:
    return Sess(r.phone, r.state, r.lang, json.loads(r.data or "{}"),
                r.handoff_until or 0, r.last_user_ts or 0, r.reminders or 0)


def load(phone: str) -> Sess:
    with SessionLocal() as s:
        r = s.get(SessionRow, phone)
        return _to_sess(r) if r else Sess(phone=phone)


def save(sess: Sess):
    with SessionLocal() as s:
        r = s.get(SessionRow, sess.phone) or SessionRow(phone=sess.phone)
        r.state, r.lang = sess.state, sess.lang
        r.data = json.dumps(sess.data, ensure_ascii=False)
        r.handoff_until, r.last_user_ts, r.reminders = sess.handoff_until, sess.last_user_ts, sess.reminders
        s.merge(r)
        s.commit()


def mark_processed(msg_id: str) -> bool:
    """True if newly recorded, False if we already saw this id."""
    with SessionLocal() as s:
        try:
            s.add(Processed(msg_id=msg_id, ts=time.time()))
            s.commit()
            return True
        except IntegrityError:
            s.rollback()
            return False


def was_seen(msg_id: str) -> bool:
    with SessionLocal() as s:
        return s.get(Processed, msg_id) is not None


def all_active():
    with SessionLocal() as s:
        rows = s.query(SessionRow).filter(SessionRow.state.notin_(["NEW", "DONE"])).all()
        return [_to_sess(r) for r in rows]


def purge_old(days=7):
    with SessionLocal() as s:
        s.execute(delete(Processed).where(Processed.ts < time.time() - days * 86400))
        s.commit()

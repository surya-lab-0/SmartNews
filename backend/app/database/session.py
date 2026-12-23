from collections.abc import Generator
import logging
import os

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


def _strip_wrapped_quotes(val: str) -> str:
    cleaned = (val or "").strip()
    if cleaned.lower().startswith("psql "):
        cleaned = cleaned[5:].strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
        cleaned = cleaned[1:-1].strip()
    return cleaned


def normalize_database_url(database_url: str) -> str:
    """Normalize PostgreSQL URLs to psycopg v3 with explicit port 5432 while preserving SQLite and SSL params."""
    cleaned = _strip_wrapped_quotes(database_url)
    if not cleaned:
        return "sqlite:////tmp/smartnews.db" if os.environ.get("VERCEL") else "sqlite:///./smartnews.db"

    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]

    if cleaned.startswith("postgresql"):
        parsed = make_url(cleaned)
        if parsed.port is None:
            parsed = parsed.set(port=5432)
            return parsed.render_as_string(hide_password=False)
    elif cleaned == "sqlite:///./smartnews.db" and os.environ.get("VERCEL"):
        # Vercel serverless code root (/var/task) is read-only; keep fallback writable in /tmp
        return "sqlite:////tmp/smartnews.db"
    return cleaned


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
    except Exception:
        # Read-only or /tmp serverless environments may not support WAL mode
        pass
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    raw_url = database_url if database_url is not None else get_settings().database_url
    url = normalize_database_url(raw_url)
    is_sqlite = url.startswith("sqlite")
    connect_args: dict = {}
    engine_kwargs = {}
    if is_sqlite:
        connect_args["check_same_thread"] = False
    else:
        # Neon suspends idle compute; connect timeout + pre-ping + 5-min pool recycle drops stale SSL cleanly.
        connect_args["connect_timeout"] = 15
        engine_kwargs["pool_recycle"] = 300

    db_engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
        **engine_kwargs,
    )

    if is_sqlite:
        event.listen(db_engine, "connect", _configure_sqlite_connection)

    return db_engine


engine = create_db_engine()
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_health(db: Session) -> bool:
    db.execute(text("SELECT 1"))
    return True

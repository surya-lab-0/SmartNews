from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def normalize_database_url(database_url: str) -> str:
    """Normalize PostgreSQL URLs to psycopg v3 with explicit port 5432 while preserving SQLite and SSL params."""
    cleaned = (database_url or "").strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]

    if cleaned.startswith("postgresql"):
        parsed = make_url(cleaned)
        if parsed.port is None:
            parsed = parsed.set(port=5432)
            return parsed.render_as_string(hide_password=False)
    return cleaned


def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.close()


def create_db_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(database_url or get_settings().database_url)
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

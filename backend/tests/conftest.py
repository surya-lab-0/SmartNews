import os
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Prevent pytest module imports from binding global SessionLocal to a production .env DATABASE_URL.
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.auth.rate_limiter import rate_limiter
from app.config import get_settings
from app.database.base import Base
from app.database.seed import ensure_default_categories
from app.database.session import create_db_engine, get_db
from app.main import create_app


@pytest.fixture()
def temp_db_engine(tmp_path, monkeypatch):
    db_file = tmp_path / "test_smartnews.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-at-least-32-characters-long")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@smartnews.test")
    get_settings.cache_clear()
    rate_limiter.reset()

    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def db_session(temp_db_engine):
    TestingSessionLocal = sessionmaker(
        bind=temp_db_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    ensure_default_categories(session)
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(temp_db_engine, db_session, monkeypatch):
    TestingSessionLocal = sessionmaker(
        bind=temp_db_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Prevent real outbound SMTP during API tests unless explicitly mocked
    from app.services.email_service import EmailSendResult, EmailService

    monkeypatch.setattr("app.main.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr("app.database.session.SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(
        EmailService,
        "send_email",
        lambda self, **_kwargs: EmailSendResult(accepted=True, status="smtp_accepted"),
    )

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

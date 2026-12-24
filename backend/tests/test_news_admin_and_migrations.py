from datetime import datetime, timezone
import os
import subprocess
import sys

from app.auth.security import hash_password
from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.subscriber import Subscriber


def test_alembic_migration_upgrade_and_downgrade(tmp_path):
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    db_path = tmp_path / "migration_test.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_path}"

    alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")
    up = subprocess.run(
        [alembic_bin, "upgrade", "head"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "0001_initial_schema" in up.stdout or up.returncode == 0

    down = subprocess.run(
        [alembic_bin, "downgrade", "base"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert down.returncode == 0


def test_news_endpoints_and_admin_access_control(client, db_session):
    cat_map = ensure_default_categories(db_session)
    now = datetime.now(timezone.utc)

    art1 = Article(
        title="AI Safety Research Published",
        url="https://bbc.co.uk/news/ai-1",
        canonical_url="https://bbc.co.uk/news/ai-1",
        source="BBC Technology",
        summary="Research highlights.",
        published_at=now,
        fetched_at=now,
        extraction_status="enriched",
    )
    art2 = Article(
        title="Indian Infrastructure Investment Rises",
        url="https://thehindu.com/news/india-1",
        canonical_url="https://thehindu.com/news/india-1",
        source="The Hindu",
        summary="Budget details.",
        published_at=now,
        fetched_at=now,
        extraction_status="rss_only",
    )
    db_session.add_all([art1, art2])
    db_session.flush()
    db_session.add(
        ArticleCategory(article_id=art1.id, category_id=cat_map["Artificial Intelligence"].id)
    )
    db_session.add(
        ArticleCategory(article_id=art2.id, category_id=cat_map["Indian News"].id)
    )

    regular_user = Subscriber(
        full_name="Regular User",
        email="regular@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
        is_admin=False,
    )
    admin_user = Subscriber(
        full_name="Admin User",
        email="admin@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
        is_admin=True,
    )
    db_session.add_all([regular_user, admin_user])
    db_session.commit()

    # Health check
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    # News filtering & search
    list_resp = client.get("/api/v1/news", params={"category": "Artificial Intelligence"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["title"] == "AI Safety Research Published"

    search_resp = client.get("/api/v1/news", params={"search": "Infrastructure"})
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1

    detail_resp = client.get(f"/api/v1/news/{art1.id}")
    assert detail_resp.status_code == 200
    assert client.get("/api/v1/news/999999").status_code == 404

    # Regular user blocked from admin APIs
    client.post(
        "/api/v1/auth/login",
        json={"email": "regular@example.com", "password": "Password123"},
    )
    assert client.get("/api/v1/admin/statistics").status_code == 403

    # Admin user can access stats & subscriber list without password exposure
    client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "Password123"},
    )
    stats_resp = client.get("/api/v1/admin/statistics")
    assert stats_resp.status_code == 200
    assert stats_resp.json()["total_articles"] == 2
    assert stats_resp.json()["total_subscribers"] == 2
    assert stats_resp.json()["smtp"]["configured"] is True

    nl_logs = client.get("/api/v1/admin/newsletter-logs")
    assert nl_logs.status_code == 200

    csrf = client.cookies.get("smartnews_csrf")
    smtp_test = client.post("/api/v1/admin/smtp/test", headers={"X-CSRF-Token": csrf})
    assert smtp_test.status_code == 200

    # Mock RSS collector for end-to-end admin verify-pipeline test
    from unittest.mock import MagicMock
    from app.collectors.rss_collector import RSSCollectionReport, RSSCollector, RawRSSArticle

    mock_report = RSSCollectionReport(
        feeds_checked=1,
        feeds_succeeded=1,
        feeds_failed=0,
        articles=[
            RawRSSArticle(
                title="Admin Pipeline Test Story",
                url="https://bbc.co.uk/news/pipeline-test-1",
                source="BBC Technology",
                summary="End-to-end pipeline verification article.",
                author="SmartNews Test",
                published_at=now,
                seed_category="Technology",
            )
        ],
    )
    import app.api.admin as admin_api_mod

    orig_pipeline = admin_api_mod.NewsCollectionPipeline

    class StubPipeline(orig_pipeline):
        def __init__(self, *args, **kwargs):
            super().__init__(
                rss_collector=MagicMock(spec=RSSCollector, collect_all=MagicMock(return_value=mock_report)),
                max_scrapes_per_run=0,
            )

    admin_api_mod.NewsCollectionPipeline = StubPipeline
    try:
        verify_resp = client.post(
            "/api/v1/admin/verify-pipeline",
            headers={"X-CSRF-Token": csrf},
            json={"subscriber_id": regular_user.id, "frequency": "daily"},
        )
    finally:
        admin_api_mod.NewsCollectionPipeline = orig_pipeline

    assert verify_resp.status_code == 200
    vdata = verify_resp.json()
    assert vdata["backend_status"] == "ok"
    assert vdata["database_status"] == "connected"
    assert vdata["collector"]["articles_inserted"] == 1
    assert vdata["newsletter"]["smtp_status"] == "smtp_accepted"
    assert vdata["newsletter"]["recipient_email"] == "admin@example.com"
    assert vdata["newsletter"]["articles_included"] >= 1
    assert "/unsubscribe?token=" in vdata["newsletter"]["unsubscribe_url"]

    subs_resp = client.get("/api/v1/admin/subscribers")
    assert subs_resp.status_code == 200
    assert "password_hash" not in subs_resp.text

    # Raw DB inspector endpoints (redacted hashes + delete + clear)
    db_overview = client.get("/api/v1/admin/db/overview")
    assert db_overview.status_code == 200
    table_names = [t["name"] for t in db_overview.json()["tables"]]
    assert "articles" in table_names
    assert "subscribers" in table_names

    sub_rows = client.get("/api/v1/admin/db/table/subscribers")
    assert sub_rows.status_code == 200
    for row in sub_rows.json()["rows"]:
        assert row["password_hash"] == "[REDACTED]"

    art_rows = client.get("/api/v1/admin/db/table/articles")
    assert art_rows.status_code == 200
    first_art_id = art_rows.json()["rows"][0]["id"]

    del_row = client.delete(
        f"/api/v1/admin/db/rows/articles/{first_art_id}",
        headers={
            "X-CSRF-Token": csrf,
            "X-Admin-Password": "Password123",
        },
    )
    assert del_row.status_code == 200

    dispatch_resp = client.post(
        "/api/v1/admin/newsletter/dispatch",
        headers={"X-CSRF-Token": csrf},
        json={"frequency": "daily", "admin_password": "Password123"},
    )
    assert dispatch_resp.status_code == 200
    assert dispatch_resp.json()["frequency"] == "daily"

    # db/clear is disabled by default unless ALLOW_ADMIN_DB_CLEAR=true
    blocked_clear = client.post(
        "/api/v1/admin/db/clear",
        headers={"X-CSRF-Token": csrf},
        json={
            "scope": "all",
            "confirm": True,
            "confirmation_phrase": "CLEAR ALL",
            "admin_password": "Password123",
        },
    )
    assert blocked_clear.status_code == 403

    from app.config import get_settings

    settings = get_settings()
    orig_allow_clear = settings.allow_admin_db_clear
    settings.allow_admin_db_clear = True
    try:
        clear_resp = client.post(
            "/api/v1/admin/db/clear",
            headers={"X-CSRF-Token": csrf},
            json={
                "scope": "all",
                "confirm": True,
                "confirmation_phrase": "CLEAR ALL",
                "admin_password": "Password123",
            },
        )
        assert clear_resp.status_code == 200
    finally:
        settings.allow_admin_db_clear = orig_allow_clear
    assert db_session.query(Article).count() == 0
    # Signed-in admin must be preserved
    assert db_session.query(Subscriber).filter(Subscriber.email == "admin@example.com").count() == 1


def test_neon_url_normalization_and_idempotent_data_migration(tmp_path):
    from sqlalchemy import create_engine, text
    from app.database.base import Base
    from app.database.session import normalize_database_url
    from app.jobs.migrate_sqlite_to_postgres import migrate_sqlite_to_target
    import app.models  # noqa: F401

    assert (
        normalize_database_url("postgres://u:p%231@ep.neon.tech/neondb?sslmode=require")
        == "postgresql+psycopg://u:p%231@ep.neon.tech:5432/neondb?sslmode=require"
    )
    assert (
        normalize_database_url("psql 'postgresql://u:p@ep.neon.tech/neondb?sslmode=require'")
        == "postgresql+psycopg://u:p@ep.neon.tech:5432/neondb?sslmode=require"
    )
    assert (
        normalize_database_url('"postgresql://u:p@ep.neon.tech/neondb?sslmode=require"')
        == "postgresql+psycopg://u:p@ep.neon.tech:5432/neondb?sslmode=require"
    )
    assert normalize_database_url("sqlite:///./smartnews.db") == "sqlite:///./smartnews.db"

    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    src_db = tmp_path / "src.db"
    tgt_db = tmp_path / "tgt.db"
    alembic_bin = os.path.join(os.path.dirname(sys.executable), "alembic")

    for path in (src_db, tgt_db):
        env = os.environ.copy()
        env["DATABASE_URL"] = f"sqlite:///{path}"
        subprocess.run([alembic_bin, "upgrade", "head"], cwd=backend_dir, env=env, check=True, capture_output=True)

    # Seed source DB with subscriber, articles (with self-referencing duplicate_of_id), and links
    src_engine = create_engine(f"sqlite:///{src_db}", future=True)
    with src_engine.begin() as conn:
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            text(
                "INSERT INTO subscribers (full_name, email, password_hash, is_verified, is_active, is_admin, created_at, updated_at) "
                "VALUES ('Ada', 'ada@example.com', 'hash123', 1, 1, 0, :ts, :ts)"
            ),
            {"ts": now_iso},
        )
        conn.execute(
            text(
                "INSERT INTO articles (title, url, canonical_url, source, published_at, discovered_at, fetched_at, last_checked_at, created_at, extraction_status) "
                "VALUES ('Primary Story', 'https://bbc.co.uk/1', 'https://bbc.co.uk/1', 'BBC', :ts, :ts, :ts, :ts, :ts, 'enriched')"
            ),
            {"ts": now_iso},
        )
        conn.execute(
            text(
                "INSERT INTO articles (title, url, canonical_url, source, published_at, discovered_at, fetched_at, last_checked_at, created_at, extraction_status, is_duplicate, duplicate_of_id) "
                "VALUES ('Dup Story', 'https://bbc.co.uk/2', 'https://bbc.co.uk/2', 'BBC', :ts, :ts, :ts, :ts, :ts, 'rss_only', 1, 1)"
            ),
            {"ts": now_iso},
        )
        conn.execute(text("INSERT INTO article_categories (article_id, category_id, confidence, is_primary) VALUES (1, 1, 0.9, 1)"))
        conn.execute(text("INSERT INTO subscriber_preferences (subscriber_id, category_id) VALUES (1, 1)"))
    src_engine.dispose()

    report1 = migrate_sqlite_to_target(sqlite_path=src_db, target_database_url=f"sqlite:///{tgt_db}")
    assert report1["categories"]["skipped"] == 9  # already seeded in tgt by Alembic 0001
    assert report1["subscribers"]["inserted"] == 1
    assert report1["articles"]["inserted"] == 2
    assert report1["article_categories"]["inserted"] == 1

    # Re-running migration must be 100% idempotent with 0 duplicates or overwrites
    report2 = migrate_sqlite_to_target(sqlite_path=src_db, target_database_url=f"sqlite:///{tgt_db}")
    assert report2["subscribers"]["inserted"] == 0
    assert report2["subscribers"]["skipped"] == 1
    assert report2["articles"]["inserted"] == 0
    assert report2["articles"]["skipped"] == 2

    tgt_engine = create_engine(f"sqlite:///{tgt_db}", future=True)
    with tgt_engine.connect() as conn:
        dup_of = conn.execute(text("SELECT duplicate_of_id FROM articles WHERE canonical_url='https://bbc.co.uk/2'")).scalar()
        assert dup_of == 1
    tgt_engine.dispose()

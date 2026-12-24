from datetime import datetime, timezone

from app.auth.rate_limiter import rate_limiter
from app.auth.security import hash_password
from app.collectors.rss_collector import clean_html_text
from app.collectors.web_scraper import WebScraper
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.jobs.repair_encoding import repair_articles_encoding
from app.models.article import Article, ArticleCategory
from app.models.subscriber import Subscriber
from app.utils.encoding import decode_http_body, repair_mojibake_text


def test_decode_http_body_and_repair_mojibake_preserves_unicode():
    sample = "Editorial note: ‘smart’ “quotes” — dash – range, ₹500 price, हिंदी समाचार."
    raw_utf8 = f"<html><head><title>News</title></head><body><p>{sample}</p></body></html>".encode("utf-8")

    # Simulate an HTTP response omitting charset in Content-Type (requests defaults this to ISO-8859-1)
    decoded = decode_http_body(raw_utf8, content_type="text/html")
    assert sample in decoded

    # Simulate genuine ScienceDaily/BBC-style Latin-1/CP1252 mojibake
    mangled_latin1 = raw_utf8.decode("latin-1")
    repaired = repair_mojibake_text(mangled_latin1)
    assert sample in repaired

    # Specific observed examples (ScienceDaily 'regionâs', BBC '3â1', pound sign)
    assert repair_mojibake_text("beneath the region\u00e2\u0080\u0099s waters") == "beneath the region’s waters"
    assert repair_mojibake_text("beat Al-Ahli 3\u00e2\u0080\u00931") == "beat Al-Ahli 3–1"
    assert repair_mojibake_text("\u00c2\u00a3125m fund") == "£125m fund"
    assert repair_mojibake_text(sample) == sample
    assert "hindi" not in clean_html_text("<p>हिंदी समाचार — ‘Auvyrix’</p>")
    assert "हिंदी समाचार — ‘Auvyrix’" == clean_html_text("<p>हिंदी समाचार — ‘Auvyrix’</p>")


def test_web_scraper_extracts_unlabeled_utf8_pages_cleanly():
    scraper = WebScraper(resolve_dns=False, check_robots=False, delay_seconds=0)
    html_bytes = (
        "<html><head><title>ScienceDaily Test</title></head>"
        "<body><article><p>Researchers say the ocean’s ecosystem recovers within “weeks” — costing ₹0 in हिंदी.</p></article></body></html>"
    ).encode("utf-8")
    decoded = decode_http_body(html_bytes, content_type="text/html")
    extracted = scraper.extract_from_html(decoded, "https://www.sciencedaily.com/releases/test.htm")
    assert extracted.title == "ScienceDaily Test"
    assert "ecosystem" in (extracted.content or "")
    assert "ocean’s" in (extracted.content or "")
    assert "“weeks”" in (extracted.content or "")
    assert "₹0" in (extracted.content or "")
    assert "हिंदी" in (extracted.content or "")


def test_repair_articles_encoding_dry_run_and_apply(db_session):
    now = datetime.now(timezone.utc)
    bad_art = Article(
        title="Just 5 minutes with AI changed nearly 1 in 3 people\u00e2\u0080\u0099s minds",
        url="https://www.sciencedaily.com/releases/2026/12/bad.htm",
        canonical_url="https://www.sciencedaily.com/releases/2026/12/bad.htm",
        source="ScienceDaily",
        summary="Research highlights the earthquake hazards lurking beneath the region\u00e2\u0080\u0099s waters.",
        published_at=now,
        fetched_at=now,
        extraction_status="enriched",
    )
    good_art = Article(
        title="Clean Article — ₹100 हिंदी",
        url="https://www.thehindu.com/clean.htm",
        canonical_url="https://www.thehindu.com/clean.htm",
        source="The Hindu",
        summary="Already clean UTF-8 summary with ‘quotes’.",
        published_at=now,
        fetched_at=now,
        extraction_status="enriched",
    )
    db_session.add_all([bad_art, good_art])
    db_session.commit()

    dry_report = repair_articles_encoding(db_session, apply=False)
    assert dry_report.scanned_count == 2
    assert dry_report.affected_articles == 1
    assert dry_report.repaired_articles == 0
    db_session.refresh(bad_art)
    assert "\u00e2\u0080\u0099" in bad_art.title

    apply_report = repair_articles_encoding(db_session, apply=True)
    assert apply_report.affected_articles == 1
    assert apply_report.repaired_articles == 1
    db_session.refresh(bad_art)
    db_session.refresh(good_art)
    assert bad_art.title == "Just 5 minutes with AI changed nearly 1 in 3 people’s minds"
    assert "region’s waters." in (bad_art.summary or "")
    assert good_art.title == "Clean Article — ₹100 हिंदी"


def test_cache_control_and_security_headers_public_vs_private(client, db_session):
    cat_map = ensure_default_categories(db_session)
    now = datetime.now(timezone.utc)
    art = Article(
        title="Cached Editorial Headline",
        url="https://bbc.co.uk/news/cached-1",
        canonical_url="https://bbc.co.uk/news/cached-1",
        source="BBC Technology",
        summary="Summary text.",
        published_at=now,
        fetched_at=now,
        extraction_status="enriched",
    )
    db_session.add(art)
    db_session.flush()
    db_session.add(ArticleCategory(article_id=art.id, category_id=cat_map["Technology"].id))

    user = Subscriber(
        full_name="Phase Two Reader",
        email="p2reader@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
        is_admin=False,
    )
    admin = Subscriber(
        full_name="Phase Two Admin",
        email="p2admin@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
        is_admin=True,
    )
    db_session.add_all([user, admin])
    db_session.commit()

    # Public news endpoints must be edge-cacheable and include security headers
    for url in ("/api/v1/news/latest?limit=6", "/api/v1/news/categories", "/api/v1/news"):
        res = client.get(url)
        assert res.status_code == 200
        assert res.headers.get("Cache-Control") == "public, s-maxage=60, stale-while-revalidate=300"
        assert res.headers.get("X-Content-Type-Options") == "nosniff"
        assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert "camera=()" in (res.headers.get("Permissions-Policy") or "")
        csp = res.headers.get("Content-Security-Policy-Report-Only") or ""
        assert "frame-ancestors 'none'" in csp
        assert "fonts.googleapis.com" in csp
        assert "fonts.gstatic.com" in csp

    # Private endpoints must NEVER return public Cache-Control (even when 401/403 or 200)
    for priv_url in (
        "/api/v1/auth/me",
        "/api/v1/admin/statistics",
        "/api/v1/subscribers/preferences",
    ):
        unauth_res = client.get(priv_url)
        assert unauth_res.status_code == 401
        assert unauth_res.headers.get("Cache-Control") == "private, no-store"

    # Sign in as subscriber and check authenticated /auth/me + /subscribers/preferences
    login_user = client.post(
        "/api/v1/auth/login",
        json={"email": "p2reader@example.com", "password": "Password123"},
    )
    assert login_user.status_code == 200
    assert login_user.headers.get("Cache-Control") == "private, no-store"

    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.headers.get("Cache-Control") == "private, no-store"

    prefs_res = client.get("/api/v1/subscribers/preferences")
    assert prefs_res.status_code == 200
    assert prefs_res.headers.get("Cache-Control") == "private, no-store"

    # Sign in as admin and verify /admin/statistics returns private, no-store
    login_admin = client.post(
        "/api/v1/auth/login",
        json={"email": "p2admin@example.com", "password": "Password123"},
    )
    assert login_admin.status_code == 200
    stats_res = client.get("/api/v1/admin/statistics")
    assert stats_res.status_code == 200
    assert stats_res.headers.get("Cache-Control") == "private, no-store"


def test_per_email_shared_rate_limits_on_auth_and_signup(client, db_session):
    settings = get_settings()
    orig = settings.rate_limit_enabled
    settings.rate_limit_enabled = True
    rate_limiter.reset(db_session)
    try:
        # Login per-email rate limit (max 8 attempts / 300s even with rotating IPs)
        for idx in range(8):
            res = client.post(
                "/api/v1/auth/login",
                json={"email": "victim@example.com", "password": "WrongPassword123"},
                headers={"X-Forwarded-For": f"10.0.0.{idx + 1}"},
            )
            assert res.status_code == 401
        blocked_login = client.post(
            "/api/v1/auth/login",
            json={"email": "VICTIM@example.com", "password": "WrongPassword123"},
            headers={"X-Forwarded-For": "10.0.0.99"},
        )
        assert blocked_login.status_code == 429
        assert int(blocked_login.headers.get("Retry-After", "0")) > 0

        # Resend verification per-email rate limit (max 3 attempts / 300s)
        for idx in range(3):
            res = client.post(
                "/api/v1/subscribers/resend-verification",
                json={"email": "resendlimit@example.com"},
                headers={"X-Forwarded-For": f"10.0.1.{idx + 1}"},
            )
            assert res.status_code == 200
        blocked_resend = client.post(
            "/api/v1/subscribers/resend-verification",
            json={"email": "resendlimit@example.com"},
            headers={"X-Forwarded-For": "10.0.1.99"},
        )
        assert blocked_resend.status_code == 429
        assert int(blocked_resend.headers.get("Retry-After", "0")) > 0

        # Register per-email rate limit (max 5 attempts / 300s)
        for idx in range(5):
            res = client.post(
                "/api/v1/subscribers/register",
                json={
                    "full_name": "Rate Tester",
                    "email": "reglimit@example.com",
                    "password": "Password123",
                    "password_confirmation": "Password123",
                    "categories": ["Technology"],
                    "delivery_frequency": "daily",
                    "consent": True,
                },
                headers={"X-Forwarded-For": f"10.0.2.{idx + 1}"},
            )
            assert res.status_code in (201, 409)
        blocked_register = client.post(
            "/api/v1/subscribers/register",
            json={
                "full_name": "Rate Tester",
                "email": "reglimit@example.com",
                "password": "Password123",
                "password_confirmation": "Password123",
                "categories": ["Technology"],
                "delivery_frequency": "daily",
                "consent": True,
            },
            headers={"X-Forwarded-For": "10.0.2.99"},
        )
        assert blocked_register.status_code == 429
        assert int(blocked_register.headers.get("Retry-After", "0")) > 0
    finally:
        settings.rate_limit_enabled = orig
        rate_limiter.reset(db_session)

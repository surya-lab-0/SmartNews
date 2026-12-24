from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from app.auth.rate_limiter import rate_limiter
from app.auth.security import hash_password, hash_token
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.jobs.backup_neon import derive_direct_postgres_url
from app.models.article import Article, ArticleCategory
from app.models.auth import AuthSession, EmailVerificationToken, PasswordResetToken
from app.models.logs import (
    AdminAuditLog,
    CollectionLog,
    EmailDeliveryLog,
    FeedCollectionLog,
    NewsletterDispatchLock,
    NewsletterLog,
    NewsletterSelectionLog,
)
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.services.email_service import EmailSendResult


def _create_user(
    db,
    *,
    email: str,
    password: str = "StrongPass1!",
    is_verified: bool = True,
    is_active: bool = True,
    is_admin: bool = False,
    frequency: str = "daily",
    category_ids: list[int] | None = None,
) -> Subscriber:
    sub = Subscriber(
        full_name="Test User",
        email=email,
        password_hash=hash_password(password),
        is_verified=is_verified,
        is_active=is_active,
        is_admin=is_admin,
    )
    db.add(sub)
    db.flush()
    db.add(
        SubscriberDeliverySetting(
            subscriber_id=sub.id,
            delivery_frequency=frequency,
            preferred_delivery_time="06:30",
            timezone="Asia/Kolkata",
        )
    )
    for cid in category_ids or []:
        db.add(SubscriberPreference(subscriber_id=sub.id, category_id=cid))
    db.commit()
    return sub


def test_password_reset_full_lifecycle_and_unknown_email(client, db_session):
    sub = _create_user(db_session, email="reader@example.com")

    # Existing login session must be invalidated after reset
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "reader@example.com", "password": "StrongPass1!"},
    )
    assert login_resp.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200

    captured_urls: list[str] = []

    def fake_send_reset(self, *, to_email, full_name, reset_url, expire_minutes):
        captured_urls.append(reset_url)
        return EmailSendResult(accepted=True, status="smtp_accepted")

    with patch("app.services.email_service.EmailService.send_password_reset_email", new=fake_send_reset):
        known_resp = client.post("/api/v1/auth/forgot-password", json={"email": "reader@example.com"})
        unknown_resp = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})

    # Same response whether or not the email exists
    assert known_resp.status_code == 200
    assert unknown_resp.status_code == 200
    assert known_resp.json()["message"] == unknown_resp.json()["message"]
    assert len(captured_urls) == 1

    raw_token = captured_urls[0].split("token=")[-1]
    stored = db_session.query(PasswordResetToken).filter(PasswordResetToken.subscriber_id == sub.id).first()
    assert stored is not None
    # Only hash is stored, never the raw token
    assert stored.token_hash != raw_token
    assert stored.token_hash == hash_token(raw_token)

    # Weak password fails signup rules
    weak_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "password": "weak", "password_confirmation": "weak"},
    )
    assert weak_resp.status_code == 422

    # Valid reset updates password, invalidates sessions, and marks token used
    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "password": "NewStrongPass2!", "password_confirmation": "NewStrongPass2!"},
    )
    assert reset_resp.status_code == 200

    # Previous session is invalidated
    assert db_session.query(AuthSession).filter(AuthSession.subscriber_id == sub.id, AuthSession.revoked_at.is_(None)).count() == 0

    # Reused token fails
    reused_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "password": "NewStrongPass3!", "password_confirmation": "NewStrongPass3!"},
    )
    assert reused_resp.status_code == 400

    # Invalid token fails
    invalid_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "nonexistent-reset-token-12345", "password": "NewStrongPass3!", "password_confirmation": "NewStrongPass3!"},
    )
    assert invalid_resp.status_code == 400

    # Expired token fails
    exp_token = "expired-token-value-123456"
    db_session.add(
        PasswordResetToken(
            subscriber_id=sub.id,
            token_hash=hash_token(exp_token),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        )
    )
    db_session.commit()
    expired_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": exp_token, "password": "NewStrongPass3!", "password_confirmation": "NewStrongPass3!"},
    )
    assert expired_resp.status_code == 400

    # New password works for login
    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "reader@example.com", "password": "NewStrongPass2!"},
    )
    assert relogin.status_code == 200


def test_forgot_password_rate_limit_with_retry_after(client, db_session):
    settings = get_settings()
    orig = settings.rate_limit_enabled
    settings.rate_limit_enabled = True
    rate_limiter.reset(db_session)
    try:
        for _ in range(5):
            r = client.post("/api/v1/auth/forgot-password", json={"email": "rl@example.com"})
            assert r.status_code == 200
        blocked = client.post("/api/v1/auth/forgot-password", json={"email": "rl@example.com"})
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        settings.rate_limit_enabled = orig
        rate_limiter.reset(db_session)


def test_self_service_account_deletion_vs_unsubscribe(client, db_session):
    cats = ensure_default_categories(db_session)
    sub = _create_user(
        db_session,
        email="delete-me@example.com",
        category_ids=[cats["Technology"].id],
    )
    art = Article(
        title="Sample Story",
        url="https://bbc.co.uk/news/sample-delete",
        canonical_url="https://bbc.co.uk/news/sample-delete",
        source="BBC News",
    )
    db_session.add(art)
    col = CollectionLog(feeds_checked=1, feeds_succeeded=1, collection_status="success")
    db_session.add(col)
    db_session.flush()
    db_session.add(
        FeedCollectionLog(
            collection_log_id=col.id,
            feed_name="BBC Tech",
            feed_url="https://feeds.bbci.co.uk/news/technology/rss.xml",
            primary_category="Technology",
            status="success",
        )
    )
    db_session.add(
        EmailDeliveryLog(
            subscriber_id=sub.id,
            article_id=art.id,
            delivery_status="failed",
            error_message="Recipient delete-me@example.com temp failure",
        )
    )
    db_session.commit()

    # Sign in
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "delete-me@example.com", "password": "StrongPass1!"},
    ).status_code == 200
    csrf = client.cookies.get("smartnews_csrf")

    # Wrong password rejected
    bad = client.post(
        "/api/v1/subscribers/delete-account",
        headers={"X-CSRF-Token": csrf},
        json={"password": "WrongPassword1!", "confirm_permanent_deletion": True},
    )
    assert bad.status_code == 401
    assert db_session.get(Subscriber, sub.id) is not None

    # Valid deletion removes subscriber, prefs, sessions, and subscriber email logs, while keeping system logs
    ok = client.post(
        "/api/v1/subscribers/delete-account",
        headers={"X-CSRF-Token": csrf},
        json={"password": "StrongPass1!", "confirm_permanent_deletion": True},
    )
    assert ok.status_code == 200
    assert db_session.query(Subscriber).filter(Subscriber.id == sub.id).count() == 0
    assert db_session.query(EmailDeliveryLog).filter(EmailDeliveryLog.subscriber_id == sub.id).count() == 0
    assert db_session.query(AuthSession).filter(AuthSession.subscriber_id == sub.id).count() == 0
    assert db_session.query(SubscriberPreference).filter(SubscriberPreference.subscriber_id == sub.id).count() == 0
    assert db_session.query(CollectionLog).count() == 1
    assert db_session.query(FeedCollectionLog).count() == 1
    assert client.get("/api/v1/auth/me").status_code == 401


def test_every_admin_route_enforces_401_and_403_and_cookies(client, db_session):
    admin_routes = [
        ("GET", "/api/v1/admin/statistics", None),
        ("GET", "/api/v1/admin/collection-status", None),
        ("GET", "/api/v1/admin/collection-logs", None),
        ("GET", "/api/v1/admin/feed-logs", None),
        ("GET", "/api/v1/admin/selection-logs", None),
        ("GET", "/api/v1/admin/articles/inspect", None),
        ("GET", "/api/v1/admin/newsletter-logs", None),
        ("GET", "/api/v1/admin/email-logs", None),
        ("GET", "/api/v1/admin/subscribers", None),
        ("GET", "/api/v1/admin/newsletter/preview-recipients?frequency=daily", None),
        ("GET", "/api/v1/admin/db/overview", None),
        ("GET", "/api/v1/admin/db/table/articles", None),
        ("POST", "/api/v1/admin/collect", {}),
        ("POST", "/api/v1/admin/smtp/test", {}),
        ("POST", "/api/v1/admin/newsletter/test", {"frequency": "daily"}),
        ("POST", "/api/v1/admin/reauth", {"admin_password": "x"}),
        ("POST", "/api/v1/admin/newsletter/dispatch", {"frequency": "daily", "admin_password": "x"}),
        ("POST", "/api/v1/admin/verify-pipeline", {"frequency": "daily"}),
        ("DELETE", "/api/v1/admin/db/rows/articles/1", None),
        ("POST", "/api/v1/admin/db/clear", {"scope": "logs", "confirm": True, "confirmation_phrase": "CLEAR LOGS", "admin_password": "x"}),
    ]

    # 1. Signed-out requests -> 401 on EVERY admin endpoint
    for method, url, body in admin_routes:
        resp = client.request(method, url, json=body)
        assert resp.status_code == 401, f"{method} {url} returned {resp.status_code}"

    # 2. Signed-in verified normal subscriber -> 403 on EVERY admin endpoint
    _create_user(db_session, email="normal@example.com", is_admin=False)
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "normal@example.com", "password": "StrongPass1!"},
    ).status_code == 200
    user_csrf = client.cookies.get("smartnews_csrf")

    for method, url, body in admin_routes:
        headers = {"X-CSRF-Token": user_csrf} if method != "GET" else {}
        resp = client.request(method, url, json=body, headers=headers)
        assert resp.status_code == 403, f"Non-admin {method} {url} returned {resp.status_code}"

    # Verify session cookie attributes (HttpOnly, SameSite, Secure flag matches config)
    login_raw = client.post(
        "/api/v1/auth/login",
        json={"email": "normal@example.com", "password": "StrongPass1!"},
    )
    set_cookie_headers = login_raw.headers.get_list("set-cookie")
    session_header = next(h for h in set_cookie_headers if h.startswith("smartnews_session="))
    assert "httponly" in session_header.lower()
    assert "samesite=lax" in session_header.lower()


def test_admin_destructive_reauth_audit_logs_and_duplicate_dispatch_guard(client, db_session):
    cats = ensure_default_categories(db_session)
    _create_user(db_session, email="boss@example.com", password="AdminPassword123!", is_admin=True, category_ids=[cats["Technology"].id])

    art1 = Article(
        title="Admin Row 1",
        url="https://bbc.co.uk/news/a1",
        canonical_url="https://bbc.co.uk/news/a1",
        source="BBC",
    )
    art2 = Article(
        title="Admin Row 2",
        url="https://bbc.co.uk/news/a2",
        canonical_url="https://bbc.co.uk/news/a2",
        source="BBC",
    )
    db_session.add_all([art1, art2])
    db_session.commit()

    assert client.post(
        "/api/v1/auth/login",
        json={"email": "boss@example.com", "password": "AdminPassword123!"},
    ).status_code == 200
    csrf = client.cookies.get("smartnews_csrf")

    # CSRF check
    assert client.post("/api/v1/admin/reauth", json={"admin_password": "AdminPassword123!"}).status_code == 403

    # Preview recipients count
    preview = client.get("/api/v1/admin/newsletter/preview-recipients?frequency=daily")
    assert preview.status_code == 200
    assert preview.json()["recipient_count"] == 1

    # Row delete without prior reauth fails (403)
    assert client.delete(f"/api/v1/admin/db/rows/articles/{art1.id}", headers={"X-CSRF-Token": csrf}).status_code == 403

    # Reauth succeeds and caches 5-minute window for row deletes
    assert client.post(
        "/api/v1/admin/reauth",
        headers={"X-CSRF-Token": csrf},
        json={"admin_password": "AdminPassword123!"},
    ).status_code == 200
    assert client.delete(f"/api/v1/admin/db/rows/articles/{art1.id}", headers={"X-CSRF-Token": csrf}).status_code == 200

    # Expire reauth > 5 mins -> blocked again
    sess = db_session.query(AuthSession).order_by(AuthSession.id.desc()).first()
    sess.admin_reauth_at = datetime.now(timezone.utc) - timedelta(minutes=6)
    db_session.commit()
    assert client.delete(f"/api/v1/admin/db/rows/articles/{art2.id}", headers={"X-CSRF-Token": csrf}).status_code == 403

    # Dispatch requires password even if row reauth is valid; wrong password denied and audited
    assert client.post(
        "/api/v1/admin/reauth",
        headers={"X-CSRF-Token": csrf},
        json={"admin_password": "AdminPassword123!"},
    ).status_code == 200
    bad_disp = client.post(
        "/api/v1/admin/newsletter/dispatch",
        headers={"X-CSRF-Token": csrf},
        json={"frequency": "daily", "admin_password": "WrongPassword!"},
    )
    assert bad_disp.status_code == 403

    good_disp = client.post(
        "/api/v1/admin/newsletter/dispatch",
        headers={"X-CSRF-Token": csrf},
        json={"frequency": "daily", "admin_password": "AdminPassword123!"},
    )
    assert good_disp.status_code == 200

    # Audit log never stores password plaintext
    audits = db_session.query(AdminAuditLog).all()
    assert len(audits) >= 3
    for entry in audits:
        assert "AdminPassword123!" not in (entry.details or "")
        assert "WrongPassword!" not in (entry.details or "")

    # Scheduled cron continues working with CRON_SECRET without password entry
    settings = get_settings()
    orig_secret = settings.cron_secret
    settings.cron_secret = "cron-secret-value-at-least-24-chars"
    try:
        cron_resp = client.get(
            "/api/v1/cron/run/daily",
            headers={"Authorization": "Bearer cron-secret-value-at-least-24-chars"},
        )
        assert cron_resp.status_code == 200
    finally:
        settings.cron_secret = orig_secret


def test_backup_helper_strips_neon_pooler_hostname():
    direct = derive_direct_postgres_url(
        "postgresql+psycopg://u:p@ep-cool-123-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    )
    assert direct == "postgresql://u:p@ep-cool-123.ap-southeast-1.aws.neon.tech:5432/neondb?sslmode=require"


def test_production_cookie_secure_origin_check_default_db_clear_and_dispatch_resume(
    client, db_session, monkeypatch
):
    from app.config import Settings
    from app.services.newsletter_service import compute_delivery_period

    # 1. Default ALLOW_ADMIN_DB_CLEAR when omitted is False; effective_cookie_secure is True in production
    monkeypatch.delenv("ALLOW_ADMIN_DB_CLEAR", raising=False)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    prod_settings = Settings(_env_file=None, app_env="production", frontend_url="https://auvyrix.vercel.app")
    assert prod_settings.allow_admin_db_clear is False
    assert prod_settings.effective_cookie_secure is True

    # Verify Set-Cookie includes Secure when app_env=production
    cats = ensure_default_categories(db_session)
    _create_user(db_session, email="secadmin@example.com", password="AdminPassword123!", is_admin=True, category_ids=[cats["Technology"].id])
    _create_user(db_session, email="sub1@example.com", password="StrongPass1!", frequency="daily", category_ids=[cats["Technology"].id])
    _create_user(db_session, email="sub2@example.com", password="StrongPass1!", frequency="daily", category_ids=[cats["Technology"].id])
    p_start, p_end = compute_delivery_period("daily", tz_name=get_settings().timezone)
    art = Article(
        title="Important Tech Story",
        url="https://bbc.co.uk/news/tech-resume-1",
        canonical_url="https://bbc.co.uk/news/tech-resume-1",
        source="BBC Technology",
        summary="Editorial summary.",
        published_at=p_start + timedelta(hours=2),
        quality_score=90.0,
        quality_status="HIGH_QUALITY",
        importance_score=80.0,
        importance_level="HIGH",
        is_qualified=True,
    )
    db_session.add(art)
    db_session.flush()
    db_session.add(ArticleCategory(article_id=art.id, category_id=cats["Technology"].id, confidence=0.9, is_primary=True))
    db_session.commit()

    settings = get_settings()
    orig_env = settings.app_env
    settings.app_env = "production"
    try:
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "secadmin@example.com", "password": "AdminPassword123!"},
        )
        assert login_res.status_code == 200
        cookie_hdr = next(h for h in login_res.headers.get_list("set-cookie") if h.startswith("smartnews_session="))
        assert "secure" in cookie_hdr.lower()
    finally:
        settings.app_env = orig_env

    # Re-authenticate on HTTP testserver so TestClient attaches non-Secure cookies for subsequent CSRF/dispatch checks
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "secadmin@example.com", "password": "AdminPassword123!"},
    ).status_code == 200
    csrf = client.cookies.get("smartnews_csrf")

    # 2. Cross-origin Origin header rejected even with CSRF token
    bad_origin = client.post(
        "/api/v1/admin/reauth",
        headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"},
        json={"admin_password": "AdminPassword123!"},
    )
    assert bad_origin.status_code == 403

    # 3. Cross-instance NewsletterDispatchLock row blocks overlapping serverless dispatch (409)
    p_start, p_end = compute_delivery_period("daily", tz_name=settings.timezone)
    d_key = f"daily:{p_start.isoformat()}:{p_end.isoformat()}"
    db_session.add(
        NewsletterDispatchLock(
            dispatch_key=d_key,
            frequency="daily",
            period_start=p_start,
            period_end=p_end,
            locked_by="other-instance@example.com",
            locked_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
    )
    db_session.commit()
    locked_resp = client.post(
        "/api/v1/admin/newsletter/dispatch",
        headers={"X-CSRF-Token": csrf},
        json={"frequency": "daily", "admin_password": "AdminPassword123!"},
    )
    assert locked_resp.status_code == 409
    db_session.query(NewsletterDispatchLock).filter(NewsletterDispatchLock.dispatch_key == d_key).delete()
    db_session.commit()

    # 4. Halfway dispatch failure resumes cleanly without emailing already-succeeded subscribers twice
    sent_to: list[str] = []

    def flaky_send(self, *, to_email, **kwargs):
        if to_email == "sub2@example.com" and "FAIL:sub2@example.com" not in sent_to:
            # First run fails on sub2 only; sub1 & secadmin succeed
            sent_to.append(f"FAIL:{to_email}")
            return EmailSendResult(accepted=False, status="failed", error_message="Transient SMTP failure")
        sent_to.append(to_email)
        return EmailSendResult(accepted=True, status="smtp_accepted")

    with patch("app.services.email_service.EmailService.send_newsletter_email", new=flaky_send):
        first_run = client.post(
            "/api/v1/admin/newsletter/dispatch",
            headers={"X-CSRF-Token": csrf},
            json={"frequency": "daily", "admin_password": "AdminPassword123!"},
        )
        assert first_run.status_code == 200
        assert first_run.json()["newsletters_failed"] == 1
        assert first_run.json()["newsletters_sent"] >= 1

        # Retry/resume sends ONLY to sub2; sub1 and secadmin are skipped_duplicate
        second_run = client.post(
            "/api/v1/admin/newsletter/dispatch",
            headers={"X-CSRF-Token": csrf},
            json={"frequency": "daily", "admin_password": "AdminPassword123!"},
        )
        assert second_run.status_code == 200
        assert second_run.json()["newsletters_sent"] == 1
        assert second_run.json()["newsletters_failed"] == 0
        assert second_run.json()["newsletters_skipped_duplicate"] >= 2
        assert sent_to.count("sub1@example.com") == 1

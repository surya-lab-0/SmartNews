from datetime import datetime, timedelta, timezone
import smtplib
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

from app.auth.security import hash_password
from app.collectors.rss_collector import RSSCollector, RSSFeedSource
from app.collectors.web_scraper import ScrapedArticleData, WebScraper
from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.logs import EmailDeliveryLog, NewsletterLog
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.scheduler.runner import (
    build_background_scheduler,
    build_scheduler,
    recover_missed_newsletter_runs,
)
from app.services.email_service import EmailService
from app.services.news_pipeline import NewsCollectionPipeline
from app.services.newsletter_service import NewsletterService, compute_delivery_period


def _create_verified_sub(
    db_session,
    *,
    email: str,
    name: str,
    category_ids: list[int],
    frequency: str = "daily",
    is_admin: bool = False,
) -> Subscriber:
    sub = Subscriber(
        full_name=name,
        email=email,
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
        is_admin=is_admin,
    )
    db_session.add(sub)
    db_session.flush()
    db_session.add(
        SubscriberDeliverySetting(
            subscriber_id=sub.id,
            delivery_frequency=frequency,
            preferred_delivery_time="06:30" if frequency == "daily" else "07:00",
            timezone="Asia/Kolkata",
        )
    )
    for cid in category_ids:
        db_session.add(SubscriberPreference(subscriber_id=sub.id, category_id=cid))
    db_session.commit()
    return sub


def _make_article(
    db_session,
    category_id: int,
    *,
    title: str,
    url: str,
    published_at: datetime | None,
    importance_score: float = 75.0,
    importance_level: str = "HIGH",
    quality_score: float = 90.0,
    discovered_at: datetime | None = None,
    updated_at_source: datetime | None = None,
    story_update_count: int = 0,
) -> Article:
    now = datetime.now(timezone.utc)
    art = Article(
        title=title,
        url=url,
        original_url=url,
        canonical_url=url,
        source="Reuters",
        publisher="Reuters",
        summary="Substantive reporting with verified facts and impact.",
        content=" ".join(["breakthrough policy economic milestone report"] * 12),
        published_at=published_at,
        updated_at_source=updated_at_source,
        discovered_at=discovered_at or (published_at or now),
        fetched_at=discovered_at or (published_at or now),
        last_checked_at=now,
        created_at=now,
        is_date_known=(published_at is not None),
        story_update_count=story_update_count,
        extraction_status="enriched",
        extraction_method="trafilatura",
        quality_score=quality_score,
        quality_status="HIGH_QUALITY",
        importance_score=importance_score,
        importance_level=importance_level,
        importance_reason="Explicit test baseline score",
        is_qualified=True,
    )
    db_session.add(art)
    db_session.flush()
    db_session.add(
        ArticleCategory(article_id=art.id, category_id=category_id, confidence=0.92, is_primary=True)
    )
    db_session.commit()
    return art


# ---------------------------------------------------------------------------
# 1. CONTINUOUS COLLECTION, DEDUP, RETRY QUEUE & TIMESTAMPS
# ---------------------------------------------------------------------------

def test_incremental_rss_avoids_rescrape_tracks_updates_and_retries_queue(db_session):
    ensure_default_categories(db_session)

    rss_run1 = b"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Tech Wire</title>
      <item>
        <title>Open Source Cloud Runtime Ships Major Release</title>
        <link>https://bbc.co.uk/news/cloud-runtime-1?utm_source=rss</link>
        <description>Initial release details.</description>
        <pubDate>Tue, 22 Dec 2026 04:00:00 GMT</pubDate>
      </item>
      <item>
        <title>Transient Timeout Article Pending Retry</title>
        <link>https://bbc.co.uk/news/timeout-story</link>
        <description>Preserved RSS summary for retry item.</description>
        <pubDate>Tue, 22 Dec 2026 05:00:00 GMT</pubDate>
      </item>
      <item>
        <title>Paywalled Blocked Story Should Stop Retrying</title>
        <link>https://bbc.co.uk/news/blocked-story</link>
        <description>Preserved RSS summary for blocked item.</description>
        <pubDate>Tue, 22 Dec 2026 05:30:00 GMT</pubDate>
      </item>
    </channel></rss>"""

    rss_run2 = b"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Tech Wire</title>
      <item>
        <title>Open Source Cloud Runtime Ships Major Release With Global Government Adoption</title>
        <link>https://bbc.co.uk/news/cloud-runtime-1?utm_source=rss</link>
        <description>Initial release details expanded significantly across European and Asian infrastructure ministries.</description>
        <pubDate>Tue, 22 Dec 2026 04:00:00 GMT</pubDate>
      </item>
    </channel></rss>"""

    session = MagicMock()
    resp1 = MagicMock(status_code=200, content=rss_run1)
    resp1.raise_for_status = MagicMock()
    resp2 = MagicMock(status_code=200, content=rss_run2)
    resp2.raise_for_status = MagicMock()
    session.get.side_effect = [resp1, resp2]

    scrape_calls: list[str] = []
    attempt_counts: dict[str, int] = {}

    def fake_scrape(url: str, **_kw):
        scrape_calls.append(url)
        attempt_counts[url] = attempt_counts.get(url, 0) + 1
        if "timeout-story" in url:
            if attempt_counts[url] == 1:
                return ScrapedArticleData(extraction_status="failed", extraction_method="rss_fallback", error_message="Request timed out")
            return ScrapedArticleData(
                title="Transient Timeout Article Pending Retry",
                summary="Recovered full summary.",
                content=" ".join(["recovered full extracted content after transient timeout"] * 8),
                canonical_url=url,
                extraction_status="enriched",
                extraction_method="readability",
            )
        if "blocked-story" in url:
            return ScrapedArticleData(extraction_status="failed", extraction_method="rss_fallback", error_message="Access restricted by publisher (HTTP 403)")
        return ScrapedArticleData(
            title="Open Source Cloud Runtime Ships Major Release",
            summary="Detailed engineering release notes.",
            content=" ".join(["cloud runtime release notes architecture benchmarks"] * 8),
            canonical_url="https://bbc.co.uk/news/cloud-runtime-1",
            extraction_status="enriched",
            extraction_method="trafilatura",
        )

    scraper = MagicMock(spec=WebScraper)
    scraper.scrape.side_effect = fake_scrape
    collector = RSSCollector(
        sources=[RSSFeedSource(name="BBC Tech", url="https://bbc.co.uk/tech.rss", category="Technology")],
        session=session,
        retry_delay_seconds=0,
    )
    pipeline = NewsCollectionPipeline(rss_collector=collector, web_scraper=scraper)

    res1 = pipeline.run(db_session, enrich_via_scraper=True)
    assert res1.articles_inserted == 3
    assert len(scrape_calls) == 3

    timeout_art = db_session.query(Article).filter(Article.url.contains("timeout-story")).one()
    blocked_art = db_session.query(Article).filter(Article.url.contains("blocked-story")).one()
    cloud_art = db_session.query(Article).filter(Article.url.contains("cloud-runtime-1")).one()

    # Permanent 403 block disables further retries; timeout schedules backoff retry
    assert blocked_art.is_permanently_blocked is True
    assert blocked_art.next_retry_at is None
    assert timeout_art.is_permanently_blocked is False
    assert timeout_art.next_retry_at is not None

    # Make retry due immediately to test retry queue processing on Cycle 2
    timeout_art.next_retry_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    scrape_calls.clear()
    res2 = pipeline.run(db_session, enrich_via_scraper=True)
    assert res2.articles_inserted == 0
    assert db_session.query(Article).count() == 3

    # Already-enriched cloud_art and blocked_art must NOT be re-scraped; ONLY timeout_art gets retried!
    assert scrape_calls == ["https://bbc.co.uk/news/timeout-story"]
    db_session.refresh(timeout_art)
    db_session.refresh(cloud_art)
    assert timeout_art.extraction_status == "enriched"
    assert timeout_art.next_retry_at is None
    assert cloud_art.story_update_count >= 1


# ---------------------------------------------------------------------------
# 2. DAILY 24-HOUR ROLLING BOUNDARY TESTS
# ---------------------------------------------------------------------------

def test_daily_rolling_24h_half_open_boundaries_and_undated_policy(db_session):
    cat_map = ensure_default_categories(db_session)
    sub = _create_verified_sub(db_session, email="daily24@example.com", name="Daily Reader", category_ids=[cat_map["Technology"].id], frequency="daily")

    # Delivery: Dec 23, 2026 at 06:30 AM IST -> UTC 2026-12-23 01:00:00
    delivery_utc = datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)
    period_start, period_end = compute_delivery_period("daily", now_utc=delivery_utc, tz_name="Asia/Kolkata")
    assert period_start == datetime(2026, 12, 22, 1, 0, tzinfo=timezone.utc)
    assert period_end == datetime(2026, 12, 23, 1, 0, tzinfo=timezone.utc)

    exact_start_art = _make_article(db_session, cat_map["Technology"].id, title="Published Exactly At Period Start", url="https://reuters.com/exact-start", published_at=period_start)
    inside_art = _make_article(db_session, cat_map["Technology"].id, title="Published Inside 24h Window", url="https://reuters.com/inside", published_at=period_start + timedelta(hours=12))
    older_art = _make_article(db_session, cat_map["Technology"].id, title="Published Before 24h Window", url="https://reuters.com/older", published_at=period_start - timedelta(seconds=1))
    exact_end_art = _make_article(db_session, cat_map["Technology"].id, title="Published Exactly At Period End", url="https://reuters.com/exact-end", published_at=period_end)
    undated_art = _make_article(db_session, cat_map["Technology"].id, title="Undated Article Discovered Today", url="https://reuters.com/undated", published_at=None, discovered_at=period_start + timedelta(hours=5))

    # Late-arriving article published 4h before window closed, discovered inside current window
    late_art = _make_article(
        db_session,
        cat_map["Technology"].id,
        title="Late Arriving RSS Story Published Yesterday Night",
        url="https://reuters.com/late-arrival",
        published_at=period_start - timedelta(hours=4),
        discovered_at=period_start + timedelta(hours=2),
    )

    sent = []
    class MockSMTP:
        def __init__(self, *_a, **_k): pass
        def __enter__(self): return self
        def __exit__(self, *_a): return False
        def starttls(self): pass
        def login(self, _u, _p): pass
        def send_message(self, msg): sent.append(msg)

    ns = NewsletterService(email_service=EmailService(smtp_factory=MockSMTP, retry_delay_seconds=0))
    orig_min_articles = ns.settings.newsletter_min_articles
    ns.settings.newsletter_min_articles = 0
    try:
        report = ns.run_for_frequency(db_session, "daily", now_utc=delivery_utc)
        assert report.newsletters_sent == 1

        delivered_ids = {
            row[0]
            for row in db_session.query(EmailDeliveryLog.article_id).filter(EmailDeliveryLog.subscriber_id == sub.id).all()
        }
        assert exact_start_art.id in delivered_ids
        assert inside_art.id in delivered_ids
        assert late_art.id in delivered_ids
        assert older_art.id not in delivered_ids
        assert exact_end_art.id not in delivered_ids
        assert undated_art.id not in delivered_ids

        # Next day run receives ONLY exact_end_art (whose published_at == Day 2 period_start), never Day 1 stories; Day 3 is empty!
        next_day_utc = delivery_utc + timedelta(days=1)
        report2 = ns.run_for_frequency(db_session, "daily", now_utc=next_day_utc)
        assert report2.newsletters_sent == 1
        day2_delivered_ids = {
            row[0]
            for row in db_session.query(EmailDeliveryLog.article_id)
            .filter(
                EmailDeliveryLog.subscriber_id == sub.id,
                EmailDeliveryLog.period_start == delivery_utc,
            )
            .all()
        }
        assert day2_delivered_ids == {exact_end_art.id}

        day3_utc = delivery_utc + timedelta(days=2)
        report3 = ns.run_for_frequency(db_session, "daily", now_utc=day3_utc)
        assert report3.newsletters_sent == 0
        assert report3.newsletters_skipped_empty == 1
    finally:
        ns.settings.newsletter_min_articles = orig_min_articles


# ---------------------------------------------------------------------------
# 3. WEEKLY (7-DAY), MONTHLY (CALENDAR/YEAR/LEAP) & TIMEZONE TESTS
# ---------------------------------------------------------------------------

def test_weekly_and_monthly_calendar_year_and_leap_boundaries(db_session):
    cat_map = ensure_default_categories(db_session)

    # Weekly boundary: Mon Dec 28, 2026 07:00 IST -> [Dec 21 07:00 IST, Dec 28 07:00 IST)
    mon_utc = datetime(2026, 12, 28, 1, 30, tzinfo=timezone.utc)
    w_start, w_end = compute_delivery_period("weekly", now_utc=mon_utc, tz_name="Asia/Kolkata")
    assert w_start == datetime(2026, 12, 21, 1, 30, tzinfo=timezone.utc)
    assert w_end == mon_utc

    # Monthly standard: Feb 1, 2027 07:00 IST -> [Jan 1 00:00 IST, Feb 1 00:00 IST)
    feb1_2027 = datetime(2027, 2, 1, 1, 30, tzinfo=timezone.utc)
    m_start, m_end = compute_delivery_period("monthly", now_utc=feb1_2027, tz_name="Asia/Kolkata")
    assert m_start == datetime(2027, 1, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    assert m_end == datetime(2027, 2, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)

    # Monthly year transition: Jan 1, 2027 07:00 IST -> [Dec 1, 2026 00:00 IST, Jan 1, 2027 00:00 IST)
    jan1_2027 = datetime(2027, 1, 1, 1, 30, tzinfo=timezone.utc)
    y_start, y_end = compute_delivery_period("monthly", now_utc=jan1_2027, tz_name="Asia/Kolkata")
    assert y_start == datetime(2026, 12, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    assert y_end == datetime(2027, 1, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)

    # Monthly leap year: Mar 1, 2024 07:00 IST -> covers Feb 29, 2024 cleanly
    mar1_2024 = datetime(2024, 3, 1, 1, 30, tzinfo=timezone.utc)
    l_start, l_end = compute_delivery_period("monthly", now_utc=mar1_2024, tz_name="Asia/Kolkata")
    assert l_start == datetime(2024, 2, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    assert l_end == datetime(2024, 3, 1, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(timezone.utc)
    assert (l_end - l_start).days == 29

    # Test Monthly selection prioritizes earlier-month HIGH/CRITICAL story & excludes current-month story
    m_sub = _create_verified_sub(db_session, email="month@example.com", name="Monthly User", category_ids=[cat_map["Science"].id, cat_map["Technology"].id], frequency="monthly")
    early_jan_critical = _make_article(
        db_session,
        cat_map["Science"].id,
        title="Early January Critical Discovery",
        url="https://reuters.com/jan-early",
        published_at=datetime(2027, 1, 3, 10, 0, tzinfo=timezone.utc),
        importance_score=92.0,
        importance_level="CRITICAL",
    )
    late_jan_med = _make_article(
        db_session,
        cat_map["Technology"].id,
        title="Late January Medium Tech Update",
        url="https://reuters.com/jan-late",
        published_at=datetime(2027, 1, 30, 10, 0, tzinfo=timezone.utc),
        importance_score=58.0,
        importance_level="MEDIUM",
    )
    feb_current = _make_article(
        db_session,
        cat_map["Technology"].id,
        title="Current Month February Story",
        url="https://reuters.com/feb-current",
        published_at=datetime(2027, 2, 1, 0, 30, tzinfo=timezone.utc),  # Already Feb 1 06:00 IST >= Feb 1 00:00 IST
        importance_score=95.0,
        importance_level="CRITICAL",
    )

    # Verify DST source timezone conversion (America/New_York EDT -04:00 vs EST -05:00 -> UTC)
    ny_edt = datetime(2027, 1, 15, 10, 0, tzinfo=ZoneInfo("America/New_York")).astimezone(timezone.utc)
    dst_art = _make_article(
        db_session,
        cat_map["Science"].id,
        title="North American Observatory DST Timestamp Story",
        url="https://reuters.com/ny-dst",
        published_at=ny_edt,
        importance_score=80.0,
        importance_level="HIGH",
    )

    sent = []
    class MockSMTP:
        def __init__(self, *_a, **_k): pass
        def __enter__(self): return self
        def __exit__(self, *_a): return False
        def starttls(self): pass
        def login(self, _u, _p): pass
        def send_message(self, msg): sent.append(msg)

    ns = NewsletterService(email_service=EmailService(smtp_factory=MockSMTP, retry_delay_seconds=0))
    sel = ns.select_articles_for_subscriber(db_session, m_sub, since_utc=m_start, until_utc=m_end, now_utc=feb1_2027, diversify_categories=True)
    flat_ids = [a["id"] for sec in sel.sections for a in sec["articles"]]
    assert early_jan_critical.id in flat_ids
    assert dst_art.id in flat_ids
    assert late_jan_med.id in flat_ids
    assert feb_current.id not in flat_ids
    # CRITICAL story from Jan 3 ranks first before MEDIUM story from Jan 30
    assert sel.sections[0]["articles"][0]["id"] == early_jan_critical.id


# ---------------------------------------------------------------------------
# 4. CROSS-FREQUENCY POLICY, SMTP FAILURE SAFETY & MISSED-RUN RECOVERY
# ---------------------------------------------------------------------------

def test_cross_frequency_policy_smtp_failure_safety_and_missed_run_recovery(db_session):
    cat_map = ensure_default_categories(db_session)
    sub = _create_verified_sub(db_session, email="recovery@example.com", name="Recovery User", category_ids=[cat_map["Business"].id], frequency="daily")
    w_sub = _create_verified_sub(db_session, email="weeklydup@example.com", name="Weekly User", category_ids=[cat_map["Business"].id], frequency="weekly")

    # Story inside Dec 22 06:30 IST daily window
    dec22_0630_ist = datetime(2026, 12, 22, 1, 0, tzinfo=timezone.utc)
    story = _make_article(
        db_session,
        cat_map["Business"].id,
        title="Central Bank Sets Benchmark Rate Policy",
        url="https://reuters.com/biz/rate-1",
        published_at=dec22_0630_ist - timedelta(hours=3),
    )

    # First: Failing SMTP must NOT mark article as delivered!
    class FailSMTP:
        def __init__(self, *_a, **_k): pass
        def __enter__(self): return self
        def __exit__(self, *_a): return False
        def starttls(self): pass
        def login(self, _u, _p): pass
        def send_message(self, _m): raise smtplib.SMTPServerDisconnected("Down")

    fail_ns = NewsletterService(email_service=EmailService(smtp_factory=FailSMTP, retry_delay_seconds=0))
    fail_rep = fail_ns.run_for_frequency(db_session, "daily", now_utc=dec22_0630_ist)
    assert fail_rep.newsletters_failed == 1
    assert db_session.query(EmailDeliveryLog).count() == 0

    # Now scheduler boots up 2 hours later (08:30 IST) and recovers missed 06:30 IST run cleanly
    sent = []
    class OkSMTP:
        def __init__(self, *_a, **_k): pass
        def __enter__(self): return self
        def __exit__(self, *_a): return False
        def starttls(self): pass
        def login(self, _u, _p): pass
        def send_message(self, msg): sent.append(msg)

    ok_ns = NewsletterService(email_service=EmailService(smtp_factory=OkSMTP, retry_delay_seconds=0))
    recovered = recover_missed_newsletter_runs(
        db=db_session,
        now_utc=datetime(2026, 12, 22, 3, 0, tzinfo=timezone.utc),  # 08:30 IST
        newsletter_service=ok_ns,
    )
    assert any(r["frequency"] == "daily" and r["sent"] == 1 for r in recovered)

    nl_row = (
        db_session.query(NewsletterLog)
        .filter(
            NewsletterLog.subscriber_id == sub.id,
            NewsletterLog.delivery_status == "smtp_accepted",
        )
        .one()
    )
    assert nl_row.is_recovered_run is True
    assert nl_row.delivery_status == "smtp_accepted"

    # Re-running recovery must NOT send duplicate emails
    sent_before = len(sent)
    recover_missed_newsletter_runs(
        db=db_session,
        now_utc=datetime(2026, 12, 22, 3, 5, tzinfo=timezone.utc),
        newsletter_service=ok_ns,
    )
    assert len(sent) == sent_before

    # Cross-frequency no_repeat check: if sub also received `story` in Daily, switching to Weekly does not repeat it
    sub.delivery_setting.delivery_frequency = "weekly"
    db_session.commit()
    w_sel = ok_ns.select_articles_for_subscriber(
        db_session,
        sub,
        since_utc=dec22_0630_ist - timedelta(days=7),
        until_utc=dec22_0630_ist + timedelta(days=1),
        exclude_already_delivered=True,
    )
    assert w_sel.total_selected == 0
    # Meanwhile w_sub (who has never received it) DOES receive it in Weekly
    w_sel_new = ok_ns.select_articles_for_subscriber(
        db_session,
        w_sub,
        since_utc=dec22_0630_ist - timedelta(days=7),
        until_utc=dec22_0630_ist + timedelta(days=1),
        exclude_already_delivered=True,
    )
    assert w_sel_new.total_selected == 1


# ---------------------------------------------------------------------------
# 5. 15-MINUTE SCHEDULER CONFIG & PART F ADMIN MONITORING API TESTS
# ---------------------------------------------------------------------------

def test_15_minute_scheduler_and_monitoring_dashboard_api(client, db_session):
    cat_map = ensure_default_categories(db_session)
    sched = build_scheduler()
    jobs = {j.id: j for j in sched.get_jobs()}
    assert "Every 60m" in jobs["periodic_news_refresh"].name

    now = datetime.now(timezone.utc)
    _make_article(
        db_session,
        cat_map["Science"].id,
        title="Monitored Science Story",
        url="https://reuters.com/sci/monitor-1",
        published_at=now - timedelta(hours=2),
    )
    _create_verified_sub(
        db_session,
        email="monadmin@example.com",
        name="Monitor Admin",
        category_ids=[cat_map["Science"].id],
        is_admin=True,
    )
    assert client.post("/api/v1/auth/login", json={"email": "monadmin@example.com", "password": "Password123"}).status_code == 200

    stats = client.get("/api/v1/admin/statistics").json()
    assert stats["news_collection_interval_minutes"] == 60
    assert stats["articles_last_24h"] >= 1
    assert stats["articles_last_7d"] >= 1
    assert stats["articles_current_month"] >= 1
    assert len(stats["frequency_summaries"]) == 3
    assert [f["frequency"] for f in stats["frequency_summaries"]] == ["daily", "weekly", "monthly"]
    assert "smtp_password" not in str(stats)


def test_background_scheduler_and_cron_endpoint_security(client):
    bg_sched = build_background_scheduler()
    bg_jobs = {j.id: j for j in bg_sched.get_jobs()}
    assert set(bg_jobs.keys()) == {
        "daily_news_collection",
        "periodic_news_refresh",
        "daily_newsletter_dispatch",
        "weekly_newsletter_dispatch",
        "monthly_newsletter_dispatch",
        "daily_article_retention_cleanup",
    }

    # Disabled when CRON_SECRET is unset
    from app.config import get_settings

    settings = get_settings()
    orig_secret = settings.cron_secret
    settings.cron_secret = ""
    try:
        disabled = client.post("/api/v1/cron/run", json={"action": "recover"})
        assert disabled.status_code == 503

        settings.cron_secret = "super-secure-render-cron-secret-key"
        unauth = client.post(
            "/api/v1/cron/run",
            json={"action": "recover"},
            headers={"X-Cron-Secret": "wrong-secret"},
        )
        assert unauth.status_code == 401

        ok = client.post(
            "/api/v1/cron/run",
            json={"action": "recover"},
            headers={"X-Cron-Secret": "super-secure-render-cron-secret-key"},
        )
        assert ok.status_code == 200
        assert ok.json()["action"] == "recover"

        # Vercel Cron / Schedules GET request with Authorization: Bearer <CRON_SECRET>
        ok_vercel = client.get(
            "/api/v1/cron/run?action=recover",
            headers={"Authorization": "Bearer super-secure-render-cron-secret-key"},
        )
        assert ok_vercel.status_code == 200
        assert ok_vercel.json()["action"] == "recover"

        ok_path_schedule = client.get(
            "/api/v1/cron/run/recover",
            headers={"Authorization": "Bearer super-secure-render-cron-secret-key"},
        )
        assert ok_path_schedule.status_code == 200
        assert ok_path_schedule.json()["action"] == "recover"
    finally:
        settings.cron_secret = orig_secret

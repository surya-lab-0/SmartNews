from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.auth.security import hash_password
from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.logs import (
    CollectionLog,
    EmailDeliveryLog,
    ExtractionAttemptLog,
    FeedCollectionLog,
    NewsletterLog,
    NewsletterSelectionLog,
)
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.services.article_retention import ArticleRetentionService
from app.services.newsletter_service import (
    _track_active_generation,
    compute_delivery_period,
)


def _create_subscriber(
    db,
    *,
    email: str,
    frequency: str,
    category_ids: list[int],
) -> Subscriber:
    sub = Subscriber(
        full_name="Test Reader",
        email=email,
        password_hash=hash_password("Password123!"),
        is_verified=True,
        is_active=True,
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
    for cid in category_ids:
        db.add(SubscriberPreference(subscriber_id=sub.id, category_id=cid))
    db.commit()
    return sub


def _create_article(
    db,
    *,
    slug: str,
    published_at: datetime | None,
    category_id: int,
    discovered_at: datetime | None = None,
) -> Article:
    disc = discovered_at or published_at or datetime.now(timezone.utc)
    art = Article(
        title=f"Editorial Story {slug}",
        url=f"https://example.com/news/{slug}",
        canonical_url=f"https://example.com/news/{slug}",
        source="BBC Technology",
        publisher="BBC Technology",
        summary="Detailed reporting summary.",
        content="Full extracted editorial body text covering key developments.",
        published_at=published_at,
        discovered_at=disc,
        fetched_at=disc,
        last_checked_at=disc,
        created_at=disc,
        is_date_known=published_at is not None,
        extraction_status="enriched",
        extraction_method="trafilatura",
        quality_score=90.0,
        quality_status="HIGH_QUALITY",
        importance_score=80.0,
        importance_level="HIGH",
        is_qualified=True,
    )
    db.add(art)
    db.flush()
    db.add(ArticleCategory(article_id=art.id, category_id=category_id, confidence=0.9, is_primary=True))
    db.commit()
    return art


def test_retention_recent_expired_dry_run_and_idempotency(db_session):
    cats = ensure_default_categories(db_session)
    tech_id = cats["Technology"].id
    now_utc = datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)  # 07:30 IST

    # 1. Published 12 hours ago -> retained
    art_12h = _create_article(db_session, slug="12h", published_at=now_utc - timedelta(hours=12), category_id=tech_id)
    # 2. Published 36 hours ago -> retained
    art_36h = _create_article(db_session, slug="36h", published_at=now_utc - timedelta(hours=36), category_id=tech_id)
    # 2b. Published 5 days (120h) ago -> retained under default 7-day (168h) retention!
    art_5d = _create_article(db_session, slug="5d", published_at=now_utc - timedelta(days=5), category_id=tech_id)
    # 3. Published 8 days (192h) ago and not required by any subscriber -> deleted when executed
    art_8d = _create_article(db_session, slug="8d", published_at=now_utc - timedelta(days=8), category_id=tech_id)

    id_12h = art_12h.id
    id_36h = art_36h.id
    id_5d = art_5d.id
    id_8d = art_8d.id

    svc = ArticleRetentionService()

    # Case 12: Dry-run identifies eligible article (>7d) without deleting it or <7d records
    dry_report = svc.run_cleanup(db_session, now_utc=now_utc, dry_run=True)
    assert dry_report.dry_run is True
    assert dry_report.retention_hours == 168
    assert dry_report.total_articles_inspected == 4
    assert dry_report.retained_younger_than_retention == 3
    assert dry_report.eligible_for_deletion == 1
    assert dry_report.articles_deleted == 0
    assert dry_report.errors == []
    assert db_session.get(Article, id_8d) is not None

    # Execute actual deletion
    exec_report = svc.run_cleanup(db_session, now_utc=now_utc, dry_run=False, batch_size=1)
    assert exec_report.dry_run is False
    assert exec_report.retained_younger_than_retention == 3
    assert exec_report.eligible_for_deletion == 1
    assert exec_report.articles_deleted == 1
    assert exec_report.errors == []
    assert db_session.get(Article, id_12h) is not None
    assert db_session.get(Article, id_36h) is not None
    assert db_session.get(Article, id_5d) is not None
    assert db_session.get(Article, id_8d) is None

    # Case 11: Running cleanup twice is idempotent and error-free
    second_report = svc.run_cleanup(db_session, now_utc=now_utc, dry_run=False)
    assert second_report.total_articles_inspected == 3
    assert second_report.retained_younger_than_retention == 3
    assert second_report.eligible_for_deletion == 0
    assert second_report.articles_deleted == 0
    assert second_report.errors == []


def test_retention_protects_weekly_monthly_and_failed_retries(db_session):
    cats = ensure_default_categories(db_session)
    tech_id = cats["Technology"].id
    sci_id = cats["Science"].id
    bus_id = cats["Business"].id
    # Thursday Dec 24, 2026 07:30 IST (02:00 UTC)
    now_utc = datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)

    # Weekly subscriber interested in Technology (upcoming Mon Dec 28 weekly window needs articles since Dec 21 07:00 IST)
    _create_subscriber(db_session, email="weekly@example.com", frequency="weekly", category_ids=[tech_id])
    # Monthly subscriber interested in Science (upcoming Jan 1 monthly window needs Dec articles)
    _create_subscriber(db_session, email="monthly@example.com", frequency="monthly", category_ids=[sci_id])
    # Daily subscriber interested in Business with a FAILED newsletter run from 4 days ago
    daily_sub = _create_subscriber(db_session, email="daily@example.com", frequency="daily", category_ids=[bus_id])

    # 4. Article published 72 hours ago (Dec 21 02:00 UTC = 07:30 IST Mon) -> inside pending weekly window
    art_72h_weekly = _create_article(
        db_session, slug="72h-weekly", published_at=now_utc - timedelta(hours=72), category_id=tech_id
    )
    # 5. Article published 5 days ago (Dec 19) -> required by monthly subscriber
    art_5d_monthly = _create_article(
        db_session, slug="5d-monthly", published_at=now_utc - timedelta(days=5), category_id=sci_id
    )
    # 6. Article published 4 days ago (Dec 20) -> required by a failed daily newsletter retry
    art_4d_failed = _create_article(
        db_session, slug="4d-failed", published_at=now_utc - timedelta(days=4), category_id=bus_id
    )
    fail_p_start, fail_p_end = compute_delivery_period(
        "daily", now_utc=now_utc - timedelta(days=3), tz_name="Asia/Kolkata"
    )
    # Ensure failed daily window covers art_4d_failed (published 4 days ago = Dec 20 02:00 UTC, between Dec 19 01:00Z and Dec 20 01:00Z? Adjust cleanly!)
    w_start = (now_utc - timedelta(days=4, hours=2))
    w_end = (now_utc - timedelta(days=3, hours=2))
    db_session.add(
        NewsletterLog(
            subscriber_id=daily_sub.id,
            frequency="daily",
            period_start=w_start,
            period_end=w_end,
            delivery_status="failed",
            error_message="Temporary SMTP disconnect",
        )
    )
    db_session.commit()

    report = ArticleRetentionService().run_cleanup(
        db_session, now_utc=now_utc, retention_hours=48, dry_run=False
    )
    assert report.protected_by_weekly_newsletter == 1
    assert report.protected_by_monthly_newsletter == 1
    assert report.protected_by_pending_or_failed_deliveries == 1
    assert report.eligible_for_deletion == 0
    assert report.articles_deleted == 0
    assert db_session.get(Article, art_72h_weekly.id) is not None
    assert db_session.get(Article, art_5d_monthly.id) is not None
    assert db_session.get(Article, art_4d_failed.id) is not None


def test_retention_deletes_completed_deliveries_and_preserves_all_logs(db_session):
    cats = ensure_default_categories(db_session)
    tech_id = cats["Technology"].id
    now_utc = datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)

    # Daily & Weekly subscribers who ALREADY completed delivery of the 4-day-old article
    daily_sub = _create_subscriber(db_session, email="done-daily@example.com", frequency="daily", category_ids=[tech_id])
    weekly_sub = _create_subscriber(db_session, email="done-weekly@example.com", frequency="weekly", category_ids=[tech_id])

    art_9d_done = _create_article(
        db_session, slug="9d-completed", published_at=now_utc - timedelta(days=9), category_id=tech_id
    )

    # Mark last closed weekly period completed for weekly_sub (Dec 14..Dec 21 covers Dec 20!)
    wk_start, wk_end = compute_delivery_period("weekly", now_utc=now_utc, tz_name="Asia/Kolkata")
    nl_log = NewsletterLog(
        subscriber_id=weekly_sub.id,
        frequency="weekly",
        period_start=wk_start,
        period_end=wk_end,
        delivery_status="smtp_accepted",
        articles_selected=1,
    )
    db_session.add(nl_log)

    col_log = CollectionLog(feeds_checked=1, feeds_succeeded=1, articles_found=1, articles_inserted=1, collection_status="success")
    db_session.add(col_log)
    db_session.flush()

    feed_log = FeedCollectionLog(
        collection_log_id=col_log.id,
        feed_name="BBC Tech",
        feed_url="https://bbc.co.uk/tech.rss",
        primary_category="Technology",
        status="success",
        articles_discovered=1,
    )
    ext_log = ExtractionAttemptLog(
        collection_log_id=col_log.id,
        article_id=art_9d_done.id,
        article_url=art_9d_done.url,
        strategy="trafilatura",
        status="success",
        content_length=1200,
    )
    sel_log = NewsletterSelectionLog(
        newsletter_log_id=nl_log.id,
        subscriber_id=weekly_sub.id,
        article_id=art_9d_done.id,
        decision="selected",
        reason="Selected: HIGH importance",
        importance_score=80.0,
        importance_level="HIGH",
        quality_score=90.0,
    )
    email_log = EmailDeliveryLog(
        subscriber_id=daily_sub.id,
        article_id=art_9d_done.id,
        newsletter_log_id=None,
        frequency="daily",
        sent_at=now_utc - timedelta(days=8),
        delivered_at=now_utc - timedelta(days=8),
        delivery_status="smtp_accepted",
    )
    db_session.add_all([feed_log, ext_log, sel_log, email_log])
    db_session.commit()

    id_9d_done = art_9d_done.id
    email_log_id = email_log.id

    # 7. Article published 9 days ago (> 168h) with all required deliveries completed -> deleted
    report = ArticleRetentionService().run_cleanup(db_session, now_utc=now_utc, dry_run=False)
    assert report.eligible_for_deletion == 1
    assert report.articles_deleted == 1
    assert report.errors == []
    assert db_session.get(Article, id_9d_done) is None

    # 8, 9, 10. All collection, feed, extraction, selection, newsletter, and email logs remain untouched!
    assert db_session.query(CollectionLog).count() == 1
    assert db_session.query(FeedCollectionLog).count() == 1
    assert db_session.query(ExtractionAttemptLog).count() == 1
    assert db_session.query(NewsletterSelectionLog).count() == 1
    assert db_session.query(NewsletterLog).count() == 1
    assert db_session.query(EmailDeliveryLog).count() == 1
    preserved_email = db_session.get(EmailDeliveryLog, email_log_id)
    assert preserved_email is not None
    assert preserved_email.delivery_status == "smtp_accepted"
    assert preserved_email.article_id is None


def test_retention_defers_during_active_newsletter_generation(db_session):
    cats = ensure_default_categories(db_session)
    tech_id = cats["Technology"].id
    now_utc = datetime(2026, 12, 24, 2, 0, tzinfo=timezone.utc)
    art = _create_article(db_session, slug="active-gen", published_at=now_utc - timedelta(days=9), category_id=tech_id)

    with _track_active_generation():
        report = ArticleRetentionService().run_cleanup(db_session, now_utc=now_utc, dry_run=False)

    assert report.protected_by_active_generation == 1
    assert report.articles_deleted == 0
    assert db_session.get(Article, art.id) is not None

from datetime import datetime, timedelta, timezone
import smtplib
from unittest.mock import MagicMock

from app.auth.security import hash_password
from app.models.article import Article, ArticleCategory
from app.models.logs import EmailDeliveryLog, NewsletterLog
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.scheduler.runner import build_scheduler
from app.services.email_service import EmailService
from app.services.newsletter_service import NewsletterService


def _seed_subscriber_and_articles(db_session, category_map):
    verified_sub = Subscriber(
        full_name="Verified Reader",
        email="verified@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
    )
    unverified_sub = Subscriber(
        full_name="Unverified Reader",
        email="unverified@example.com",
        password_hash=hash_password("Password123"),
        is_verified=False,
        is_active=True,
    )
    unsubscribed_sub = Subscriber(
        full_name="Unsubscribed Reader",
        email="unsub@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=False,
    )
    db_session.add_all([verified_sub, unverified_sub, unsubscribed_sub])
    db_session.flush()

    for sub in (verified_sub, unverified_sub, unsubscribed_sub):
        db_session.add(
            SubscriberDeliverySetting(
                subscriber_id=sub.id,
                delivery_frequency="daily",
                preferred_delivery_time="06:30",
                timezone="Asia/Kolkata",
            )
        )
        db_session.add(
            SubscriberPreference(
                subscriber_id=sub.id,
                category_id=category_map["Technology"].id,
            )
        )

    now = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)  # 06:30 IST scheduled window end
    tech_article = Article(
        title="Open Cloud Architecture Advances",
        url="https://bbc.co.uk/news/tech-1",
        canonical_url="https://bbc.co.uk/news/tech-1",
        source="BBC Technology",
        summary="Concise engineering summary.",
        published_at=now - timedelta(hours=4),
        fetched_at=now,
        extraction_status="enriched",
    )
    sports_article = Article(
        title="Cricket Test Match Recap",
        url="https://bbc.co.uk/sport/cricket-1",
        canonical_url="https://bbc.co.uk/sport/cricket-1",
        source="BBC Sport",
        summary="Sports summary that should not match Technology subscriber.",
        published_at=now - timedelta(hours=3),
        fetched_at=now,
        extraction_status="rss_only",
    )
    db_session.add_all([tech_article, sports_article])
    db_session.flush()

    db_session.add(
        ArticleCategory(article_id=tech_article.id, category_id=category_map["Technology"].id)
    )
    db_session.add(
        ArticleCategory(article_id=sports_article.id, category_id=category_map["Sports"].id)
    )
    db_session.commit()
    return verified_sub, tech_article


def test_newsletter_matching_mock_smtp_and_duplicate_prevention(db_session):
    from app.database.seed import ensure_default_categories

    category_map = ensure_default_categories(db_session)
    verified_sub, tech_article = _seed_subscriber_and_articles(db_session, category_map)

    sent_messages = []

    class MockSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self):
            pass

        def login(self, _user, _pw):
            pass

        def send_message(self, msg):
            sent_messages.append(msg)

    email_service = EmailService(smtp_factory=MockSMTP, retry_delay_seconds=0)
    newsletter_service = NewsletterService(email_service=email_service)

    fixed_now = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)  # 06:30 IST
    first_report = newsletter_service.run_for_frequency(db_session, "daily", now_utc=fixed_now)

    assert first_report.subscribers_targeted == 1
    assert first_report.newsletters_sent == 1
    assert len(sent_messages) == 1
    html_part = sent_messages[0].get_body(preferencelist=("html",)).get_content()
    assert tech_article.title in html_part
    assert "Highlights of the Day" in html_part
    assert "Read Full Story" in html_part
    assert "Cricket Test Match Recap" not in html_part
    assert "/unsubscribe?token=" in html_part

    # Duplicate run for the same period must be skipped
    second_report = newsletter_service.run_for_frequency(db_session, "daily", now_utc=fixed_now)
    assert second_report.newsletters_skipped_duplicate == 1
    assert second_report.newsletters_sent == 0
    assert len(sent_messages) == 1

    # Next day run without new articles skips empty newsletter & never resends same article
    next_day = fixed_now + timedelta(days=1)
    third_report = newsletter_service.run_for_frequency(db_session, "daily", now_utc=next_day)
    assert third_report.newsletters_skipped_empty == 1
    assert len(sent_messages) == 1

    assert (
        db_session.query(EmailDeliveryLog)
        .filter(
            EmailDeliveryLog.subscriber_id == verified_sub.id,
            EmailDeliveryLog.article_id == tech_article.id,
        )
        .count()
        == 1
    )


def test_smtp_failure_logs_error_and_retries(db_session):
    from app.database.seed import ensure_default_categories

    category_map = ensure_default_categories(db_session)
    _seed_subscriber_and_articles(db_session, category_map)

    attempts = 0

    class FailingSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self):
            pass

        def login(self, _user, _pw):
            pass

        def send_message(self, _msg):
            nonlocal attempts
            attempts += 1
            raise smtplib.SMTPServerDisconnected("Simulated SMTP failure")

    email_service = EmailService(smtp_factory=FailingSMTP, retry_delay_seconds=0)
    newsletter_service = NewsletterService(email_service=email_service)

    report = newsletter_service.run_for_frequency(
        db_session,
        "daily",
        now_utc=datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc),
    )
    assert attempts == 3  # 1 initial + 2 configured retries
    assert report.newsletters_failed == 1
    log = db_session.query(NewsletterLog).first()
    assert log.delivery_status == "failed"
    assert "Simulated SMTP failure" in (log.error_message or "")


def test_scheduler_configures_expected_ist_jobs():
    scheduler = build_scheduler()
    jobs = {job.id: job for job in scheduler.get_jobs()}
    assert set(jobs.keys()) == {
        "daily_news_collection",
        "periodic_news_refresh",
        "daily_newsletter_dispatch",
        "weekly_newsletter_dispatch",
        "monthly_newsletter_dispatch",
        "daily_article_retention_cleanup",
    }
    assert jobs["daily_news_collection"].max_instances == 1
    assert jobs["periodic_news_refresh"].max_instances == 1
    assert jobs["daily_newsletter_dispatch"].coalesce is True
    assert jobs["daily_article_retention_cleanup"].max_instances == 1
    assert jobs["daily_article_retention_cleanup"].coalesce is True

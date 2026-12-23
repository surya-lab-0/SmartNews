from datetime import datetime, timedelta, timezone

from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.auth.security import hash_password
from app.services.email_service import EmailService
from app.services.newsletter_service import NewsletterService


def test_redesigned_newsletter_html_and_plain_text_scenarios(db_session):
    cat_map = ensure_default_categories(db_session)
    now = datetime(2026, 12, 22, 1, 0, tzinfo=timezone.utc)  # 06:30 IST scheduled daily run

    sub = Subscriber(
        full_name="Aarav Sharma",
        email="aarav@example.com",
        password_hash=hash_password("Password123"),
        is_verified=True,
        is_active=True,
    )
    db_session.add(sub)
    db_session.flush()
    db_session.add(
        SubscriberDeliverySetting(
            subscriber_id=sub.id,
            delivery_frequency="daily",
            preferred_delivery_time="06:30",
            timezone="Asia/Kolkata",
        )
    )
    db_session.add_all(
        [
            SubscriberPreference(subscriber_id=sub.id, category_id=cat_map["Technology"].id),
            SubscriberPreference(subscriber_id=sub.id, category_id=cat_map["Science"].id),
        ]
    )

    # Critical story with image & long headline
    critical_art = Article(
        title="Global Consortium Confirms Historic Fusion Energy Net-Gain Milestone Across Three Independent Reactor Facilities",
        url="https://reuters.com/science/fusion-milestone",
        canonical_url="https://reuters.com/science/fusion-milestone",
        source="Reuters",
        publisher="Reuters",
        summary="<p>Researchers verify sustained net energy gain &amp; publish peer-reviewed benchmarks for commercial grid timelines.</p>",
        content=" ".join(["breakthrough science fusion milestone researchers energy"] * 12),
        image_url="https://reuters.com/media/fusion-photo.jpg",
        published_at=now - timedelta(hours=2),
        fetched_at=now,
        extraction_status="enriched",
        importance_score=91.0,
        importance_level="CRITICAL",
        quality_score=95.0,
        quality_status="HIGH_QUALITY",
        importance_reason="Confirmed breaking scientific breakthrough",
        is_qualified=True,
    )
    # Medium story without image -> must NOT show Breaking/High badge or broken img
    medium_art = Article(
        title="Open Standards Group Releases Updated Embedded Compiler Guide",
        url="https://arstechnica.com/tech/compiler-guide",
        canonical_url="https://arstechnica.com/tech/compiler-guide",
        source="Ars Technica",
        publisher="Ars Technica",
        summary="New documentation clarifies cross-compilation targets for enterprise developers.",
        image_url=None,
        published_at=now - timedelta(hours=4),
        fetched_at=now - timedelta(hours=4),
        extraction_status="rss_only",
        importance_score=61.0,
        importance_level="MEDIUM",
        quality_score=70.0,
        quality_status="ACCEPTABLE",
        importance_reason="Relevant technical update",
        is_qualified=True,
    )
    db_session.add_all([critical_art, medium_art])
    db_session.flush()
    db_session.add(ArticleCategory(article_id=critical_art.id, category_id=cat_map["Science"].id, confidence=0.95, is_primary=True))
    db_session.add(ArticleCategory(article_id=medium_art.id, category_id=cat_map["Technology"].id, confidence=0.88, is_primary=True))
    db_session.commit()

    sent_messages = []

    class MockSMTP:
        def __init__(self, *_a, **_k):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *_a):
            return False
        def starttls(self):
            pass
        def login(self, _u, _p):
            pass
        def send_message(self, msg):
            sent_messages.append(msg)

    ns = NewsletterService(email_service=EmailService(smtp_factory=MockSMTP, retry_delay_seconds=0))
    report = ns.run_for_frequency(db_session, "daily", now_utc=now)
    assert report.newsletters_sent == 1
    assert len(sent_messages) == 1

    msg = sent_messages[0]
    html_part = msg.get_body(preferencelist=("html",)).get_content()
    text_part = msg.get_body(preferencelist=("plain",)).get_content()

    # Masthead & personalized header
    assert "Your News, Thoughtfully Curated." in html_part
    assert "Good morning, <strong style=\"color:#FFFFFF;\">Aarav Sharma</strong>." in html_part
    assert "DAILY EDITION" in html_part
    assert "2 curated stories | 2 categories" in html_part

    # Highlights section
    assert "THE STORIES WORTH YOUR ATTENTION" in html_part
    assert critical_art.title in html_part

    # Category descriptions (Jinja2 HTML-escapes apostrophes cleanly)
    assert "Scientific discoveries, space exploration, climate, and medicine" in html_part
    assert "Today&#39;s technology developments, platforms, and cybersecurity updates" in html_part

    # Card features: image rendered once for critical_art, omitted cleanly for medium_art; raw <p> stripped from summary
    assert html_part.count("<img ") == 1
    assert "https://reuters.com/media/fusion-photo.jpg" in html_part
    assert "<p>Researchers" not in html_part
    assert "Researchers verify sustained net energy gain &amp; publish peer-reviewed benchmarks" in html_part

    # Importance badge shown for CRITICAL, not multiplied onto MEDIUM
    assert "BREAKING" in html_part
    assert html_part.count("BREAKING") == 1

    # Responsive & email-client safety checks
    assert "max-width:680px" in html_part
    assert "@media only screen and (max-width: 620px)" in html_part
    assert "<!--[if mso]>" in html_part
    assert "prefers-color-scheme: dark" in html_part
    assert "Read Full Story &rarr;" in html_part
    assert "Your interests. Your news. One thoughtful briefing." in html_part
    assert "Manage Preferences" in html_part
    assert "/unsubscribe?token=" in html_part

    # Plain-text version parity
    assert "SMARTNEWS | DAILY EDITION" in text_part
    assert "Good morning, Aarav Sharma." in text_part
    assert "THE STORIES WORTH YOUR ATTENTION" in text_part
    assert "[BREAKING]" in text_part
    assert "Read Full Story -> https://reuters.com/science/fusion-milestone" in text_part


def test_weekly_and_monthly_editions_single_category_and_long_description():
    email_service = EmailService()
    long_desc = "Long paragraph text " * 40
    sections = [
        {
            "category_name": "Indian News",
            "category_description": "Key national developments and policy news across India",
            "articles": [
                {
                    "id": 1,
                    "title": "Parliament Approves Digital Public Infrastructure Framework",
                    "url": "https://thehindu.com/news/national/dpi-1",
                    "summary": long_desc[:317] + "...",
                    "source": "The Hindu",
                    "image_url": None,
                    "published_label": "Dec 22, 2026",
                    "importance_score": 78.5,
                    "importance_level": "HIGH",
                    "is_rss_fallback": False,
                }
            ],
        }
    ]

    weekly_html = email_service.render_newsletter_html(
        subscriber_name="Priya Nair",
        frequency_label="Weekly",
        period_heading="Highlights of the Week",
        newsletter_date="December 22, 2026",
        sections=sections,
        unsubscribe_url="http://localhost:5173/unsubscribe?token=xyz",
        preferences_url="http://localhost:5173/preferences",
    )
    assert "WEEKLY EDITION" in weekly_html
    assert "1 curated story | 1 category" in weekly_html
    assert "HIGH IMPORTANCE" in weekly_html
    assert "BREAKING" not in weekly_html
    assert "<img " not in weekly_html

    monthly_html = email_service.render_newsletter_html(
        subscriber_name="Priya Nair",
        frequency_label="Monthly",
        period_heading="Highlights of the Month",
        newsletter_date="December 22, 2026",
        sections=sections,
        unsubscribe_url="http://localhost:5173/unsubscribe?token=xyz",
        preferences_url="http://localhost:5173/preferences",
    )
    assert "MONTHLY EDITION" in monthly_html

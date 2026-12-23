from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import requests

from app.auth.security import hash_password
from app.collectors.rss_collector import RSSCollector, RSSFeedSource
from app.collectors.web_scraper import ScrapedArticleData, WebScraper
from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.logs import (
    CollectionLog,
    EmailDeliveryLog,
    ExtractionAttemptLog,
    FeedCollectionLog,
    NewsletterSelectionLog,
)
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.services.categorizer import RuleBasedCategorizer
from app.services.deduplicator import find_duplicate_match
from app.services.email_service import EmailService
from app.services.importance_scorer import (
    evaluate_article_importance,
    evaluate_global_qualification,
)
from app.services.news_pipeline import NewsCollectionPipeline
from app.services.newsletter_service import NewsletterService
from app.services.quality_validator import evaluate_article_quality


def _make_subscriber(db_session, *, email: str, name: str, category_id: int, frequency: str = "daily", is_admin: bool = False) -> Subscriber:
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
            preferred_delivery_time="06:30",
            timezone="Asia/Kolkata",
        )
    )
    db_session.add(
        SubscriberPreference(
            subscriber_id=sub.id,
            category_id=category_id,
        )
    )
    db_session.commit()
    return sub


# ---------------------------------------------------------------------------
# 1. RSS COLLECTION TESTS
# ---------------------------------------------------------------------------

def test_rss_collection_handles_empty_invalid_retries_and_duplicate_entries():
    valid_xml = b"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Tech Feed</title>
      <item>
        <title>Major Semiconductor Breakthrough Announced</title>
        <link>https://bbc.co.uk/news/chip-1?utm_source=rss</link>
        <description>Researchers unveil next-generation architecture.</description>
        <pubDate>Mon, 21 Dec 2026 04:00:00 GMT</pubDate>
      </item>
      <item>
        <title>Major Semiconductor Breakthrough Announced</title>
        <link>https://bbc.co.uk/news/chip-1?utm_source=rss</link>
        <description>Duplicate entry inside feed.</description>
      </item>
      <item>
        <title>   </title>
        <link>https://bbc.co.uk/news/empty-title</link>
      </item>
    </rss>"""
    empty_xml = b"""<?xml version="1.0" encoding="UTF-8" ?><rss version="2.0"><channel><title>Empty</title></channel></rss>"""

    attempts = {"retry_feed": 0}

    def fake_get(url, **_kwargs):
        resp = MagicMock()
        if "retry.rss" in url:
            attempts["retry_feed"] += 1
            if attempts["retry_feed"] == 1:
                resp.status_code = 503
                err = requests.HTTPError("Service Unavailable", response=resp)
                resp.raise_for_status.side_effect = err
                return resp
            resp.status_code = 200
            resp.content = valid_xml
            resp.raise_for_status = MagicMock()
            return resp
        if "empty.rss" in url:
            resp.status_code = 200
            resp.content = empty_xml
            resp.raise_for_status = MagicMock()
            return resp
        if "invalid.rss" in url:
            resp.status_code = 200
            resp.content = b"<not valid xml at all"
            resp.raise_for_status = MagicMock()
            return resp
        resp.status_code = 404
        resp.raise_for_status.side_effect = requests.HTTPError("Not Found", response=resp)
        return resp

    session = MagicMock()
    session.get.side_effect = fake_get

    collector = RSSCollector(
        sources=[
            RSSFeedSource(name="Retry Feed", url="https://bbc.co.uk/retry.rss", category="Technology"),
            RSSFeedSource(name="Empty Feed", url="https://bbc.co.uk/empty.rss", category="Science"),
            RSSFeedSource(name="Invalid Feed", url="https://bbc.co.uk/invalid.rss", category="Business"),
            RSSFeedSource(name="Missing Feed", url="https://bbc.co.uk/missing.rss", category="Sports"),
        ],
        session=session,
        max_retries=1,
        retry_delay_seconds=0,
    )
    report = collector.collect_all()

    assert report.feeds_checked == 4
    assert report.feeds_succeeded == 2  # Retry Feed recovered + Empty Feed valid XML
    assert report.feeds_failed == 2     # Invalid Feed + 404 Missing Feed isolated
    assert attempts["retry_feed"] == 2
    assert len(report.feed_logs) == 4
    assert len(report.articles) == 2    # Empty title entry skipped cleanly


# ---------------------------------------------------------------------------
# 2. MULTI-STRATEGY EXTRACTION FALLBACK TESTS
# ---------------------------------------------------------------------------

def test_multi_strategy_extraction_fallbacks_and_edge_cases():
    scraper = WebScraper(resolve_dns=False, check_robots=False, delay_seconds=0, max_retries=1, retry_delay_seconds=0)
    sample_html = """<!doctype html><html><head>
      <title>Climate Study Uncovers Ocean Shift</title>
      <meta name="description" content="Scientists measure deep current acceleration across Atlantic basins." />
    </head><body>
      <nav>Menu links privacy policy cookies</nav>
      <article>
        <p>Oceanographers published comprehensive findings showing measurable shifts in deep circulation currents over the past decade.</p>
        <p>The multi-year satellite and buoy dataset provides high-precision confirmation for global climate models.</p>
      </article>
      <footer>Copyright SmartNews Test</footer>
    </body></html>"""

    # Strategy 1: Trafilatura succeeds
    with patch("app.collectors.web_scraper.trafilatura.extract", return_value="Oceanographers published comprehensive findings showing measurable shifts in deep circulation currents across basins."):
        res1 = scraper.extract_from_html(sample_html, "https://bbc.co.uk/science/1")
    assert res1.extraction_status == "enriched"
    assert res1.extraction_method == "trafilatura"
    assert "Oceanographers" in (res1.content or "")

    # Strategy 2: Trafilatura fails -> Readability fallback succeeds
    with patch("app.collectors.web_scraper.trafilatura.extract", return_value=None):
        res2 = scraper.extract_from_html(sample_html, "https://bbc.co.uk/science/2")
    assert res2.extraction_status == "enriched"
    assert res2.extraction_method == "readability"
    assert "deep circulation" in (res2.content or "")

    # Strategy 3: Trafilatura & Readability fail -> BeautifulSoup fallback succeeds
    with patch("app.collectors.web_scraper.trafilatura.extract", return_value=None), patch.object(
        WebScraper, "_extract_with_readability", return_value=(None, None, "Readability failed")
    ):
        res3 = scraper.extract_from_html(sample_html, "https://bbc.co.uk/science/3")
    assert res3.extraction_status == "enriched"
    assert res3.extraction_method == "beautifulsoup"
    assert "comprehensive findings" in (res3.content or "")

    # Strategy 4: All HTML extractors fail on short/empty body -> RSS fallback preserves RSS summary
    short_html = "<html><body><div>Subscribe to continue reading. Enable JavaScript.</div></body></html>"
    with patch("app.collectors.web_scraper.trafilatura.extract", return_value=None), patch.object(
        WebScraper, "_extract_with_readability", return_value=(None, None, "Empty")
    ):
        res4 = scraper.extract_from_html(
            short_html,
            "https://bbc.co.uk/science/4",
            rss_summary="Concise RSS summary retained when full page cannot be extracted.",
        )
    assert res4.extraction_status == "rss_only"
    assert res4.extraction_method == "rss_fallback"
    assert "Concise RSS summary" in (res4.summary or "")

    # Invalid HTML & missing metadata handled safely
    invalid_res = scraper.extract_from_html("", "https://bbc.co.uk/science/5", rss_summary="RSS meta kept.")
    assert invalid_res.extraction_method == "rss_fallback"

    # Network timeout falls back cleanly without crashing
    timeout_session = MagicMock()
    timeout_session.get.side_effect = requests.Timeout("Timed out")
    timeout_scraper = WebScraper(
        session=timeout_session,
        resolve_dns=False,
        check_robots=False,
        delay_seconds=0,
        max_retries=1,
        retry_delay_seconds=0,
    )
    timeout_res = timeout_scraper.scrape("https://bbc.co.uk/science/timeout", rss_summary="Preserved summary")
    assert timeout_res.extraction_status == "failed"
    assert timeout_res.extraction_method == "rss_fallback"
    assert timeout_res.summary == "Preserved summary"


# ---------------------------------------------------------------------------
# 3. QUALITY SCORING, 3-LEVEL DEDUPLICATION & CATEGORIZATION
# ---------------------------------------------------------------------------

def test_quality_scoring_and_three_level_deduplication(db_session):
    ensure_default_categories(db_session)
    now = datetime.now(timezone.utc)

    high_q = evaluate_article_quality(
        title="ISRO Announces Next Lunar Sample Return Mission",
        url="https://thehindu.com/sci/lunar-1",
        content=" ".join(["word"] * 45),  # > 200 chars and >= 25 words
        summary="ISRO unveils architecture and timeline for its next lunar mission.",
        published_at=now,
        publisher="The Hindu",
        author="Science Desk",
        categories=["Science", "Indian News"],
    )
    assert high_q.score == 100.0
    assert high_q.status == "HIGH_QUALITY"

    partial_q = evaluate_article_quality(
        title="Short Wire Update",
        url="https://bbc.co.uk/wire/1",
        content=None,
        summary="RSS description snippet.",
        published_at=None,
        publisher="BBC World",
        author=None,
        categories=["World News"],
    )
    assert partial_q.score < 60.0
    assert partial_q.status == "PARTIAL"
    assert partial_q.is_usable is True
    assert "content" in partial_q.missing_fields

    # Seed primary article to test 3 levels of deduplication
    art = Article(
        title="Central Bank Holds Benchmark Interest Rate Amid Inflation Watch",
        url="https://reuters.com/markets/rbi-rate-decision",
        canonical_url="https://reuters.com/markets/rbi-rate-decision",
        source="Reuters",
        publisher="Reuters",
        summary="Policy committee retains neutral stance.",
        content="The central bank policy committee voted to hold benchmark lending rates steady while monitoring food inflation trajectories across domestic and global markets.",
        published_at=now,
        fetched_at=now,
        extraction_status="enriched",
    )
    db_session.add(art)
    db_session.commit()

    # Level 1: URL canonicalization
    m1 = find_duplicate_match(
        db_session,
        canonical_url="https://reuters.com/markets/rbi-rate-decision",
        title="Different headline",
        publisher="Reuters",
    )
    assert m1 is not None and m1.level == "exact_url"

    # Level 2: Title similarity (different publisher)
    m2 = find_duplicate_match(
        db_session,
        canonical_url="https://bbc.co.uk/business/rate-hold",
        title="Central Bank holds benchmark interest rates amid inflation watch",
        publisher="BBC Business",
        published_at=now,
    )
    assert m2 is not None and m2.level == "title_similarity" and m2.same_publisher is False

    # Level 3: Content similarity with distinct headline
    m3 = find_duplicate_match(
        db_session,
        canonical_url="https://thehindu.com/business/monetary-policy-update",
        title="Monetary Policy Committee Keeps Repo Steady",
        publisher="The Hindu",
        content="Central bank policy committee voted to hold benchmark lending rates steady while monitoring food inflation trajectories across domestic markets.",
        published_at=now,
    )
    assert m3 is not None and m3.level == "content_similarity"

    # Multi-label confidence categorization
    cats = RuleBasedCategorizer().categorize_with_confidence(
        title="India Announces National AI Regulation and Safety Research Policy",
        summary="New ministry guidelines apply to foundation models in New Delhi.",
        seed_category="Artificial Intelligence",
        region="india",
    )
    names = {c.category for c in cats}
    assert {"Artificial Intelligence", "Indian News", "Politics"}.issubset(names)
    assert all(0.0 < c.confidence <= 1.0 for c in cats)


# ---------------------------------------------------------------------------
# 4. IMPORTANCE SCORING & SUBSCRIBER-INDEPENDENCE INVARIANT
# ---------------------------------------------------------------------------

def test_importance_scoring_scenarios_and_subscriber_count_independence(db_session):
    cat_map = ensure_default_categories(db_session)
    now = datetime.now(timezone.utc)

    # Major breaking science discovery vs ordinary gadget deal vs old article
    major_science = evaluate_article_importance(
        title="Breakthrough Clinical Trial Vaccine Discovery Reaches Historic Milestone",
        summary="Researchers unveil first-ever peer-reviewed breakthrough from global consortium.",
        content=" ".join(["breakthrough science vaccine trial researchers"] * 12),
        publisher="Nature",
        published_at=now - timedelta(hours=2),
        category_confidence=0.95,
        quality_score=95.0,
        coverage_count=3,
        now_utc=now,
    )
    ordinary_gossip = evaluate_article_importance(
        title="Top 10 Weekly Roundup Best Deals Buying Guide Review",
        summary="Hands-on recap and opinion review of accessories.",
        content=None,
        publisher="Unknown",
        published_at=now - timedelta(days=10),
        category_confidence=0.50,
        quality_score=45.0,
        coverage_count=1,
        now_utc=now,
    )
    old_important = evaluate_article_importance(
        title="Supreme Court Passes Historic National Legislation",
        summary="Announces sweeping policy reform.",
        publisher="Reuters",
        published_at=now - timedelta(days=14),
        category_confidence=0.90,
        quality_score=90.0,
        coverage_count=2,
        now_utc=now,
    )
    repeated_dup = evaluate_article_importance(
        title="Breakthrough Clinical Trial Vaccine Discovery Reaches Historic Milestone",
        publisher="Reuters",
        published_at=now - timedelta(hours=2),
        category_confidence=0.95,
        quality_score=95.0,
        coverage_count=3,
        is_duplicate=True,
        now_utc=now,
    )

    assert major_science.importance_level == "CRITICAL"
    assert major_science.importance_score >= 85.0
    assert ordinary_gossip.importance_level == "LOW"
    assert ordinary_gossip.importance_score < 50.0
    assert old_important.importance_level != "CRITICAL"  # Old article must never become Breaking/Critical
    assert repeated_dup.importance_level != "CRITICAL"
    assert repeated_dup.novelty_score <= 28.0

    # CRITICAL ARCHITECTURAL INVARIANT:
    # Create 25 Technology subscribers and 1 Science subscriber.
    # Article importance scores & global qualification MUST NOT change!
    science_art = Article(
        title="Breakthrough NASA Telescope Discovery Detects Exoplanet Water Vapor",
        url="https://sciencedaily.com/releases/2026/12/exoplanet-water.htm",
        canonical_url="https://sciencedaily.com/releases/2026/12/exoplanet-water.htm",
        source="ScienceDaily",
        publisher="ScienceDaily",
        summary="Scientists announce first-ever spectral water signature discovery.",
        content=" ".join(["nasa telescope breakthrough science researchers discovery"] * 12),
        published_at=now - timedelta(hours=3),
        fetched_at=now,
        extraction_status="enriched",
        extraction_method="trafilatura",
    )
    tech_art = Article(
        title="Software Tool Minor Patch Notes Announced",
        url="https://arstechnica.com/gadgets/patch-notes-1",
        canonical_url="https://arstechnica.com/gadgets/patch-notes-1",
        source="Ars Technica",
        publisher="Ars Technica",
        summary="Weekly roundup of minor bug fixes.",
        published_at=now - timedelta(days=5),
        fetched_at=now,
        extraction_status="rss_only",
        extraction_method="rss_fallback",
    )
    db_session.add_all([science_art, tech_art])
    db_session.flush()
    db_session.add(ArticleCategory(article_id=science_art.id, category_id=cat_map["Science"].id, confidence=0.95, is_primary=True))
    db_session.add(ArticleCategory(article_id=tech_art.id, category_id=cat_map["Technology"].id, confidence=0.80, is_primary=True))
    db_session.commit()

    ns = NewsletterService(email_service=EmailService(retry_delay_seconds=0))
    pool_before, _ = ns.build_global_news_pool(db_session, since_utc=now - timedelta(days=7), now_utc=now)
    before_scores = {science_art.id: science_art.importance_score, tech_art.id: tech_art.importance_score}
    before_qualified = {science_art.id: science_art.is_qualified, tech_art.id: tech_art.is_qualified}

    # Now add 25 Technology subscribers while Science stays at 1 subscriber
    science_sub = _make_subscriber(db_session, email="sci@example.com", name="Sci Reader", category_id=cat_map["Science"].id)
    for i in range(25):
        _make_subscriber(db_session, email=f"tech{i}@example.com", name=f"Tech {i}", category_id=cat_map["Technology"].id)

    # Reset cached score fields and recompute after subscriber spike to prove zero dependence
    for a in (science_art, tech_art):
        a.importance_score = 0.0
        a.importance_level = "LOW"
        a.importance_reason = None
    db_session.commit()

    pool_after, _ = ns.build_global_news_pool(db_session, since_utc=now - timedelta(days=7), now_utc=now)
    assert science_art.importance_score == before_scores[science_art.id]
    assert tech_art.importance_score == before_scores[tech_art.id]
    assert science_art.is_qualified == before_qualified[science_art.id]
    assert science_art in pool_before and science_art in pool_after

    # Furthermore, verify two different subscribers seeing the same article see identical global importance score
    sub_both = _make_subscriber(db_session, email="both@example.com", name="Both Reader", category_id=cat_map["Science"].id)
    db_session.add(SubscriberPreference(subscriber_id=sub_both.id, category_id=cat_map["Technology"].id))
    db_session.commit()

    sel1 = ns.select_articles_for_subscriber(db_session, science_sub, since_utc=now - timedelta(days=7), now_utc=now)
    sel2 = ns.select_articles_for_subscriber(db_session, sub_both, since_utc=now - timedelta(days=7), now_utc=now)
    sci_score_1 = sel1.sections[0]["articles"][0]["importance_score"]
    sci_score_2 = next(a["importance_score"] for sec in sel2.sections for a in sec["articles"] if a["id"] == science_art.id)
    assert sci_score_1 == sci_score_2


# ---------------------------------------------------------------------------
# 5. DYNAMIC NEWSLETTER SELECTION (NO FIXED 6-ARTICLE LIMIT)
# ---------------------------------------------------------------------------

def test_dynamic_selection_removes_six_limit_and_handles_periods_and_size_caps(db_session):
    cat_map = ensure_default_categories(db_session)
    # Scheduled Monday 07:00 IST (01:30 UTC) and Daily 06:30 IST (01:00 UTC) reference timestamps
    daily_now = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)   # Mon 06:30 IST
    weekly_now = datetime(2026, 12, 21, 1, 30, tzinfo=timezone.utc) # Mon 07:00 IST
    now = daily_now

    tech_sub = _make_subscriber(db_session, email="dynamic@example.com", name="Dynamic User", category_id=cat_map["Technology"].id)
    weekly_sub = _make_subscriber(db_session, email="weekly@example.com", name="Weekly User", category_id=cat_map["Business"].id, frequency="weekly")
    monthly_sub = _make_subscriber(db_session, email="monthly@example.com", name="Monthly User", category_id=cat_map["Education"].id, frequency="monthly")
    empty_sub = _make_subscriber(db_session, email="empty@example.com", name="Empty User", category_id=cat_map["Sports"].id)

    # Seed 10 distinct qualified high-importance Technology stories (> old limit of 6) + 1 low-importance story
    distinct_topics = [
        "European Cloud Sovereignty Legislation Passes Parliament",
        "Critical Zero-Day Vulnerability Patched Across Enterprise Routers",
        "India Approves Semiconductor Foundry Fabrication Subsidy",
        "Open Source Consortium Unveils Hardware Firmware Standard",
        "National Grid Deploys Automated Substation Cybersecurity Shields",
        "Telecom Regulators Mandate Post-Encryption Network Audits",
        "Global Chip Supply Chain Agreement Signed in Tokyo Summit",
        "Breakthrough Memory Architecture Lowers Data Center Power",
        "Autonomous Port Logistics Network Launches in Chennai",
        "Browser Engine Isolates Memory Safety Runtime Flaws",
    ]
    for i, headline in enumerate(distinct_topics):
        art = Article(
            title=headline,
            url=f"https://reuters.com/tech/story-{i}",
            canonical_url=f"https://reuters.com/tech/story-{i}",
            source="Reuters",
            publisher="Reuters",
            summary="Major breakthrough policy announcement affecting global computing supply chains.",
            content=" ".join(["breakthrough semiconductor legislation policy security researchers"] * 10),
            published_at=now - timedelta(hours=1 + i),
            fetched_at=now,
            extraction_status="enriched",
            extraction_method="trafilatura",
        )
        db_session.add(art)
        db_session.flush()
        db_session.add(ArticleCategory(article_id=art.id, category_id=cat_map["Technology"].id, confidence=0.92, is_primary=True))

    low_tech = Article(
        title="Weekly Roundup Best Deals Promo Code Accessories",
        url="https://unknownblog.example.com/deals-1",
        canonical_url="https://unknownblog.example.com/deals-1",
        source="Unknown",
        publisher="Unknown",
        summary="Hands-on buying guide.",
        published_at=now - timedelta(hours=2),
        fetched_at=now,
        extraction_status="rss_only",
        extraction_method="rss_fallback",
    )
    db_session.add(low_tech)
    db_session.flush()
    db_session.add(ArticleCategory(article_id=low_tech.id, category_id=cat_map["Technology"].id, confidence=0.60, is_primary=True))

    # Weekly & Monthly articles
    biz_art = Article(
        title="Central Bank Announces Historic Interest Rate Policy",
        url="https://thehindu.com/business/rate-weekly",
        canonical_url="https://thehindu.com/business/rate-weekly",
        source="The Hindu",
        publisher="The Hindu",
        summary="RBI Governor outlines inflation targets.",
        content=" ".join(["central bank rbi inflation interest rate historic announcement"] * 10),
        published_at=now - timedelta(days=4),
        fetched_at=now,
        extraction_status="enriched",
    )
    edu_art = Article(
        title="National University Curriculum Legislation Approved",
        url="https://bbc.co.uk/education/curriculum-monthly",
        canonical_url="https://bbc.co.uk/education/curriculum-monthly",
        source="BBC Education",
        publisher="BBC Education",
        summary="Parliament approves sweeping higher-education scholarship reform.",
        content=" ".join(["university legislation curriculum scholarship policy parliament"] * 10),
        published_at=datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc),  # Previous calendar month (Nov 2026)
        fetched_at=now,
        extraction_status="enriched",
    )
    db_session.add_all([biz_art, edu_art])
    db_session.flush()
    db_session.add(ArticleCategory(article_id=biz_art.id, category_id=cat_map["Business"].id, confidence=0.90, is_primary=True))
    db_session.add(ArticleCategory(article_id=edu_art.id, category_id=cat_map["Education"].id, confidence=0.90, is_primary=True))
    db_session.commit()

    sent_payloads = []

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
            sent_payloads.append(msg)

    ns = NewsletterService(email_service=EmailService(smtp_factory=MockSMTP, retry_delay_seconds=0))

    # Daily run: tech_sub gets ALL 10 qualified tech stories (not capped at 6!) and excludes low_tech; empty_sub gets skipped!
    daily_report = ns.run_for_frequency(db_session, "daily", now_utc=now)
    assert daily_report.newsletters_sent == 1
    assert daily_report.newsletters_skipped_empty == 1
    delivered_tech_count = (
        db_session.query(EmailDeliveryLog)
        .filter(EmailDeliveryLog.subscriber_id == tech_sub.id)
        .count()
    )
    assert delivered_tech_count == 10
    assert (
        db_session.query(EmailDeliveryLog)
        .filter(EmailDeliveryLog.subscriber_id == tech_sub.id, EmailDeliveryLog.article_id == low_tech.id)
        .count()
        == 0
    )
    assert db_session.query(NewsletterSelectionLog).count() >= 11

    # Weekly & Monthly dispatch work across their exact IST windows
    weekly_report = ns.run_for_frequency(db_session, "weekly", now_utc=weekly_now)
    assert weekly_report.newsletters_sent == 1
    monthly_report = ns.run_for_frequency(db_session, "monthly", now_utc=weekly_now)
    assert monthly_report.newsletters_sent == 1

    # Email HTML byte-size safeguard trims cleanly if newsletter_max_html_bytes is tight
    orig_max_bytes = ns.settings.newsletter_max_html_bytes
    ns.settings.newsletter_max_html_bytes = 12000
    try:
        trimmed = ns._enforce_email_size_safeguard(
            subscriber_name="Size Check",
            frequency_label="Daily",
            period_heading="Highlights of the Day",
            newsletter_date="December 22, 2026",
            sections=[
                {
                    "category_name": "Technology",
                    "articles": [
                        {
                            "id": i,
                            "title": f"Headline {i} " + ("x" * 120),
                            "url": f"https://reuters.com/{i}",
                            "summary": "Summary " + ("y" * 200),
                            "source": "Reuters",
                            "importance_level": "HIGH",
                            "importance_score": 80.0 - i,
                        }
                        for i in range(10)
                    ],
                }
            ],
            unsubscribe_url="http://localhost:5173/unsubscribe?token=abc",
            preferences_url="http://localhost:5173/preferences",
        )
        kept_total = sum(len(s["articles"]) for s in trimmed)
        assert 1 <= kept_total < 10
    finally:
        ns.settings.newsletter_max_html_bytes = orig_max_bytes


# ---------------------------------------------------------------------------
# 6. PIPELINE LOGS & EXTENDED ADMIN MONITORING API TESTS
# ---------------------------------------------------------------------------

def test_pipeline_cross_publisher_coverage_and_admin_monitoring(client, db_session):
    cat_map = ensure_default_categories(db_session)
    now = datetime.now(timezone.utc)

    # Mock RSS report with two different publishers reporting the same breakthrough event
    session = MagicMock()
    rss_xml = b"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0"><channel><title>Global Feed</title>
      <item>
        <title>NASA Announces Historic Fusion Propulsion Breakthrough</title>
        <link>https://reuters.com/science/nasa-fusion-1</link>
        <description>Major aerospace breakthrough could cut deep space transit times.</description>
        <source>Reuters</source>
      </item>
      <item>
        <title>NASA Announces Historic Fusion Propulsion Breakthrough</title>
        <link>https://bbc.co.uk/news/science-nasa-fusion</link>
        <description>Independent BBC reporting on the NASA fusion announcement.</description>
        <source>BBC Science &amp; Environment</source>
      </item>
    </channel></rss>"""
    rss_resp = MagicMock()
    rss_resp.status_code = 200
    rss_resp.content = rss_xml
    rss_resp.raise_for_status = MagicMock()
    session.get.return_value = rss_resp

    collector = RSSCollector(
        sources=[RSSFeedSource(name="Global Science", url="https://bbc.co.uk/sci.rss", category="Science")],
        session=session,
        retry_delay_seconds=0,
    )
    scraper = MagicMock(spec=WebScraper)
    scraper.scrape.side_effect = lambda url, **_kw: ScrapedArticleData(
        title="NASA Announces Historic Fusion Propulsion Breakthrough",
        summary="Independent detailed coverage of the breakthrough propulsion test.",
        content=" ".join(["nasa fusion breakthrough propulsion researchers milestone"] * 12),
        author="Science Reporter",
        published_at=now,
        canonical_url=url,
        extraction_status="enriched",
        extraction_method="trafilatura",
        attempt_logs=[{"strategy": "trafilatura", "status": "success", "content_length": 400, "error_message": None}],
    )

    pipeline = NewsCollectionPipeline(rss_collector=collector, web_scraper=scraper)
    res = pipeline.run(db_session, enrich_via_scraper=True)

    assert res.articles_inserted == 2
    assert res.duplicates_detected == 1
    assert db_session.query(FeedCollectionLog).count() == 1
    assert db_session.query(ExtractionAttemptLog).count() == 2

    primary = db_session.query(Article).filter(Article.is_duplicate.is_(False)).first()
    dup = db_session.query(Article).filter(Article.is_duplicate.is_(True)).first()
    assert primary is not None and dup is not None
    assert primary.coverage_count == 2
    assert dup.duplicate_of_id == primary.id

    # Admin APIs expose Part E stats & inspection endpoints
    _make_subscriber(db_session, email="monitor@example.com", name="Admin", category_id=cat_map["Science"].id, is_admin=True)
    login = client.post("/api/v1/auth/login", json={"email": "monitor@example.com", "password": "Password123"})
    assert login.status_code == 200

    stats = client.get("/api/v1/admin/statistics").json()
    assert stats["total_rss_feeds"] >= 1
    assert stats["extracted_articles_count"] == 2
    assert stats["duplicates_detected_count"] == 1
    assert len(stats["importance_level_counts"]) == 4

    inspected = client.get("/api/v1/admin/articles/inspect").json()
    assert len(inspected) == 2
    assert inspected[0]["impact_score"] > 0

    feed_logs = client.get("/api/v1/admin/feed-logs").json()
    assert len(feed_logs) == 1


def test_unbounded_selection_beyond_25_and_optional_cap(db_session):
    from app.models.article import ArticleCategory, Category
    from app.services.newsletter_service import NewsletterService

    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    cat_map = {c.category_name: c for c in db_session.query(Category).all()}
    tech_sub = _make_subscriber(
        db_session,
        email="unbounded@example.com",
        name="Unbounded Reader",
        category_id=cat_map["Technology"].id,
    )

    # Create 30 genuinely distinct qualified articles in Technology (above the old fixed 25 cap)
    distinct_headlines = [
        "European Regulators Approve Open Firmware Mandate for Mobile Devices",
        "Tokyo Engineers Demonstrate Solid State Cell Exceeding 600 Wh Per Kilogram",
        "Subsea Fiber Trunk Links Mumbai and Marseille with 400 Terabit Capacity",
        "Apache Foundation Patches Critical Memory Flaw Across Enterprise Proxies",
        "Bengaluru Robotics Lab Unveils Warehouse Picking Arm Using Tactile Vision",
        "Swiss Cryptographers Standardize Lattice Signature Benchmarks",
        "California Grid Operators Deploy Utility Scale Sodium Storage Banks",
        "ARM Reveals Reference Server Core Targeting Low Power Edge Clusters",
        "Montreal Compiler Team Cuts WebAssembly Cold Start Latency by Half",
        "ISRO Validates Optical Laser Downlink Between Low Earth Orbit Craft",
        "Dutch Lithography Supplier Ships Next Generation Numerical Aperture Optics",
        "Mozilla Integrates Hardware Enclave Key Isolation Into Desktop Nightly",
        "Korean Foundry Begins Pilot Wafer Fabrication on Two Nanometer Gate Node",
        "Munich Automotive Group Adopts Deterministic Ethernet Across Cockpit Buses",
        "US Maritime Agency Installs Autonomous Radar Collision Avoidance Fleetwide",
        "CERN Data Center Transitions Compute Nodes to Direct Liquid Immersion",
        "Nordic Telecom Consortium Tests Direct Satellite Voice Handset Roaming",
        "Oxford Materials Group Synthesizes Flexible Perovskite Tandem Panels",
        "MIT Kernel Researchers Eliminate Lock Contention in NVMe Block Queues",
        "Singapore Port Automates Crane Telemetry Using Private Five G Slices",
        "Canadian Microgrid Startup Connects Rural Hospitals via Solar Inverters",
        "French Sovereign Cloud Provider Launches Confidential Virtual Machines",
        "Taiwan Packaging Plants Expand Glass Substrate Capacity for Chiplets",
        "German Rail Modernizes Signaling Network with Fault Tolerant Switches",
        "Australian Observatory Commissions Acoustic Sensor Array for Ocean Mapping",
        "Linux Maintainers Merge Real Time Preemption Patches Into Mainline Tree",
        "Brazilian Fintech Consortium Deploys Instant Settlement Messaging Bus",
        "Japanese Shipyard Trials Methane Fuel Cell Auxiliary Propulsion Units",
        "UK Energy Lab Completes Long Duration Compressed Air Cavern Demonstration",
        "Indian Academic Consortium Releases Multilingual Speech Corpus Under Open License",
    ]
    for idx, headline in enumerate(distinct_headlines):
        art = Article(
            title=headline,
            url=f"https://reuters.com/tech/unbounded-{idx}",
            canonical_url=f"https://reuters.com/tech/unbounded-{idx}",
            source="Reuters",
            publisher="Reuters",
            summary=f"{headline} according to technical documentation released today.",
            content=" ".join([f"{headline.lower()} technical report publication"] * 8),
            published_at=now - timedelta(hours=1, minutes=idx),
            fetched_at=now,
            discovered_at=now,
            created_at=now,
            last_checked_at=now,
            extraction_status="enriched",
            extraction_method="trafilatura",
            quality_score=85.0,
            quality_status="HIGH_QUALITY",
            importance_score=72.0,
            importance_level="HIGH",
            source_credibility_score=94.0,
            is_qualified=True,
        )
        db_session.add(art)
        db_session.flush()
        db_session.add(
            ArticleCategory(
                article_id=art.id,
                category_id=cat_map["Technology"].id,
                confidence=0.92,
                is_primary=True,
            )
        )
    db_session.commit()

    ns = NewsletterService()
    # Default newsletter_max_articles == 0 returns ALL 30 qualified stories (no fixed 25 cap)
    res_unbounded = ns.select_articles_for_subscriber(
        db_session,
        tech_sub,
        since_utc=now - timedelta(hours=24),
        now_utc=now,
        exclude_already_delivered=False,
    )
    assert res_unbounded.total_selected == 30

    # Explicit optional cap is still respected if configured
    res_capped = ns.select_articles_for_subscriber(
        db_session,
        tech_sub,
        since_utc=now - timedelta(hours=24),
        now_utc=now,
        exclude_already_delivered=False,
        max_articles=12,
    )
    assert res_capped.total_selected == 12


def test_minimum_25_stories_backfill_when_window_has_fewer(db_session):
    from app.models.article import ArticleCategory, Category
    from app.services.newsletter_service import NewsletterService

    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    cat_map = {c.category_name: c for c in db_session.query(Category).all()}
    tech_sub = _make_subscriber(
        db_session,
        email="min25@example.com",
        name="Min 25 Reader",
        category_id=cat_map["Technology"].id,
    )

    # 10 stories inside the 24h window + 20 older qualified unread stories from 2-4 days ago (30 total in Technology)
    headlines_30 = [
        "European Regulators Approve Open Firmware Mandate for Mobile Devices",
        "Tokyo Engineers Demonstrate Solid State Cell Exceeding 600 Wh Per Kilogram",
        "Subsea Fiber Trunk Links Mumbai and Marseille with 400 Terabit Capacity",
        "Apache Foundation Patches Critical Memory Flaw Across Enterprise Proxies",
        "Bengaluru Robotics Lab Unveils Warehouse Picking Arm Using Tactile Vision",
        "Swiss Cryptographers Standardize Lattice Signature Benchmarks",
        "California Grid Operators Deploy Utility Scale Sodium Storage Banks",
        "ARM Reveals Reference Server Core Targeting Low Power Edge Clusters",
        "Montreal Compiler Team Cuts WebAssembly Cold Start Latency by Half",
        "ISRO Validates Optical Laser Downlink Between Low Earth Orbit Craft",
        "Dutch Lithography Supplier Ships Next Generation Numerical Aperture Optics",
        "Mozilla Integrates Hardware Enclave Key Isolation Into Desktop Nightly",
        "Korean Foundry Begins Pilot Wafer Fabrication on Two Nanometer Gate Node",
        "Munich Automotive Group Adopts Deterministic Ethernet Across Cockpit Buses",
        "US Maritime Agency Installs Autonomous Radar Collision Avoidance Fleetwide",
        "CERN Data Center Transitions Compute Nodes to Direct Liquid Immersion",
        "Nordic Telecom Consortium Tests Direct Satellite Voice Handset Roaming",
        "Oxford Materials Group Synthesizes Flexible Perovskite Tandem Panels",
        "MIT Kernel Researchers Eliminate Lock Contention in NVMe Block Queues",
        "Singapore Port Automates Crane Telemetry Using Private Five G Slices",
        "Canadian Microgrid Startup Connects Rural Hospitals via Solar Inverters",
        "French Sovereign Cloud Provider Launches Confidential Virtual Machines",
        "Taiwan Packaging Plants Expand Glass Substrate Capacity for Chiplets",
        "German Rail Modernizes Signaling Network with Fault Tolerant Switches",
        "Australian Observatory Commissions Acoustic Sensor Array for Ocean Mapping",
        "Linux Maintainers Merge Real Time Preemption Patches Into Mainline Tree",
        "Brazilian Fintech Consortium Deploys Instant Settlement Messaging Bus",
        "Japanese Shipyard Trials Methane Fuel Cell Auxiliary Propulsion Units",
        "UK Energy Lab Completes Long Duration Compressed Air Cavern Demonstration",
        "Indian Academic Consortium Releases Multilingual Speech Corpus Under Open License",
    ]
    for idx, headline in enumerate(headlines_30):
        # First 10 inside 24h window; remaining 20 from 2-3 days ago
        pub_at = now - timedelta(hours=1 + idx) if idx < 10 else now - timedelta(days=2, hours=idx)
        art = Article(
            title=headline,
            url=f"https://reuters.com/tech/min25-{idx}",
            canonical_url=f"https://reuters.com/tech/min25-{idx}",
            source="Reuters",
            publisher="Reuters",
            summary=f"{headline} technical report summary.",
            content=" ".join([f"{headline.lower()} technical publication"] * 8),
            published_at=pub_at,
            fetched_at=now,
            discovered_at=now,
            created_at=now,
            last_checked_at=now,
            extraction_status="enriched",
            extraction_method="trafilatura",
            quality_score=85.0,
            quality_status="HIGH_QUALITY",
            importance_score=72.0,
            importance_level="HIGH",
            source_credibility_score=94.0,
            is_qualified=True,
        )
        db_session.add(art)
        db_session.flush()
        db_session.add(
            ArticleCategory(
                article_id=art.id,
                category_id=cat_map["Technology"].id,
                confidence=0.92,
                is_primary=True,
            )
        )

    # Unrelated Sports story inside window must NOT leak into Technology subscriber
    sports_art = Article(
        title="Global Cricket Championship Final Set for Melbourne",
        url="https://bbc.co.uk/sport/min25-cricket",
        canonical_url="https://bbc.co.uk/sport/min25-cricket",
        source="BBC Sport",
        publisher="BBC Sport",
        summary="Championship tournament details announced.",
        content=" ".join(["cricket tournament final melbourne stadium"] * 10),
        published_at=now - timedelta(hours=2),
        fetched_at=now,
        discovered_at=now,
        created_at=now,
        last_checked_at=now,
        extraction_status="enriched",
        extraction_method="trafilatura",
        quality_score=85.0,
        quality_status="HIGH_QUALITY",
        importance_score=75.0,
        importance_level="HIGH",
        source_credibility_score=88.0,
        is_qualified=True,
    )
    db_session.add(sports_art)
    db_session.flush()
    db_session.add(
        ArticleCategory(
            article_id=sports_art.id,
            category_id=cat_map["Sports"].id,
            confidence=0.95,
            is_primary=True,
        )
    )
    db_session.commit()

    ns = NewsletterService()
    res = ns.select_articles_for_subscriber(
        db_session,
        tech_sub,
        since_utc=now - timedelta(hours=24),
        now_utc=now,
        exclude_already_delivered=True,
    )
    assert res.total_selected == 25
    flat_ids = [a["id"] for sec in res.sections for a in sec["articles"]]
    assert sports_art.id not in flat_ids

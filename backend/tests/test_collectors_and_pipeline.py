from datetime import datetime, timezone
from unittest.mock import MagicMock

import requests

from app.collectors.rss_collector import RSSCollector, RSSFeedSource
from app.collectors.web_scraper import WebScraper, validate_safe_public_url
from app.models.article import Article
from app.services.categorizer import RuleBasedCategorizer
from app.services.deduplicator import (
    are_titles_similar,
    normalize_url,
)
from app.services.news_pipeline import NewsCollectionPipeline

SAMPLE_RSS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Tech Feed</title>
    <item>
      <title>Open Source AI Models Expand in Bengaluru</title>
      <link>https://bbc.co.uk/news/technology-1001?utm_source=rss&amp;fbclid=xyz</link>
      <description>&lt;p&gt;Engineers in India launch new machine learning benchmarks.&lt;/p&gt;</description>
      <pubDate>Mon, 21 Dec 2026 04:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Missing Date Science Briefing</title>
      <link>https://bbc.co.uk/news/science-1002</link>
      <description>Briefing on climate telemetry.</description>
    </item>
  </channel>
</rss>
"""


def test_rss_collector_handles_valid_and_unavailable_feeds():
    session = MagicMock()

    good_resp = MagicMock()
    good_resp.content = SAMPLE_RSS_XML
    good_resp.raise_for_status = MagicMock()

    def side_effect(url, **_kwargs):
        if "failing" in url:
            raise requests.Timeout("Feed timed out")
        return good_resp

    session.get.side_effect = side_effect

    sources = [
        RSSFeedSource(name="BBC Tech", url="https://bbc.co.uk/tech.rss", category="Technology"),
        RSSFeedSource(name="Broken Feed", url="https://failing.example/rss", category="Science"),
    ]

    collector = RSSCollector(sources=sources, session=session)
    report = collector.collect_all()

    assert report.feeds_checked == 2
    assert report.feeds_succeeded == 1
    assert report.feeds_failed == 1
    assert len(report.unavailable_feeds) == 1
    assert report.unavailable_feeds[0]["name"] == "Broken Feed"
    assert len(report.articles) == 2
    assert report.articles[0].published_at == datetime(2026, 12, 21, 4, 0, tzinfo=timezone.utc)
    assert report.articles[1].published_at is None
    assert "<p>" not in (report.articles[0].summary or "")


def test_ssrf_protection_blocks_localhost_private_ips_and_unapproved_domains():
    for bad_url in [
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/internal",
        "file:///etc/passwd",
        "https://evil-unapproved-domain.example/article",
    ]:
        ok, reason = validate_safe_public_url(bad_url, resolve_dns=False)
        assert not ok, f"Expected {bad_url} to be blocked, got reason={reason}"

    ok, _ = validate_safe_public_url("https://www.bbc.co.uk/news/technology-1001", resolve_dns=False)
    assert ok


def test_web_scraper_enforces_robots_and_extracts_html_safely():
    session = MagicMock()

    robots_resp = MagicMock()
    robots_resp.status_code = 200
    robots_resp.text = "User-agent: *\nDisallow: /private/\nAllow: /\n"

    html_resp = MagicMock()
    html_resp.status_code = 200
    html_resp.headers = {"Content-Type": "text/html; charset=utf-8"}
    html_resp.encoding = "utf-8"
    html_resp.iter_content.return_value = [
        b"""<!doctype html><html><head>
        <title>Scraped Headline</title>
        <meta property="og:title" content="Scraped OG Headline" />
        <meta name="description" content="Clean summary text." />
        <meta name="author" content="Asha Rao" />
        <meta property="article:published_time" content="2026-12-21T05:00:00Z" />
        <link rel="canonical" href="https://bbc.co.uk/news/technology-1001" />
        </head><body><article><p>Structured editorial reporting on open source infrastructure and resilience.</p></article></body></html>"""
    ]
    html_resp.raise_for_status = MagicMock()

    def get_side_effect(url, **_kwargs):
        if url.endswith("/robots.txt"):
            return robots_resp
        return html_resp

    session.get.side_effect = get_side_effect

    scraper = WebScraper(session=session, resolve_dns=False, delay_seconds=0)

    # Blocked by robots.txt
    blocked = scraper.scrape("https://bbc.co.uk/private/secret")
    assert blocked.extraction_status == "failed"
    assert "robots.txt" in (blocked.error_message or "")

    # Allowed URL extracts metadata cleanly
    scraped = scraper.scrape("https://bbc.co.uk/news/technology-1001?utm_source=test")
    assert scraped.extraction_status == "enriched"
    assert scraped.title == "Scraped OG Headline"
    assert scraped.author == "Asha Rao"
    assert scraped.canonical_url == "https://bbc.co.uk/news/technology-1001"


def test_deduplication_and_categorization_rules():
    u1 = normalize_url("https://www.bbc.co.uk/news/tech-1/?utm_source=x&fbclid=y#top")
    u2 = normalize_url("https://bbc.co.uk/news/tech-1")
    assert u1 == u2

    assert are_titles_similar(
        "India launches new AI research initiative",
        "India launches new AI research initiative!",
    )

    categorizer = RuleBasedCategorizer()
    cats = categorizer.categorize(
        title="New machine learning software center opens in Bengaluru, India",
        summary="Open source AI model researchers collaborate on cloud tools.",
        seed_category="Technology",
        region="india",
    )
    assert "Technology" in cats
    assert "Artificial Intelligence" in cats
    assert "Indian News" in cats
    assert "Quantum Computing" not in cats


def test_unified_pipeline_retains_rss_on_scrape_failure_and_prevents_duplicates(db_session):
    session = MagicMock()
    rss_resp = MagicMock()
    rss_resp.content = SAMPLE_RSS_XML
    rss_resp.raise_for_status = MagicMock()
    session.get.return_value = rss_resp

    collector = RSSCollector(
        sources=[RSSFeedSource(name="BBC Tech", url="https://bbc.co.uk/tech.rss", category="Technology")],
        session=session,
    )

    failing_scraper = MagicMock()
    failing_scraper.scrape.side_effect = lambda _url: type(
        "Res", (), {"extraction_status": "failed", "error_message": "Timeout"}
    )()

    pipeline = NewsCollectionPipeline(rss_collector=collector, web_scraper=failing_scraper)
    first_run = pipeline.run(db_session, enrich_via_scraper=True)

    assert first_run.articles_found == 2
    assert first_run.articles_inserted == 2
    assert first_run.extraction_failures == 2
    assert db_session.query(Article).count() == 2

    # Second run with same RSS articles must not insert duplicate records
    second_run = pipeline.run(db_session, enrich_via_scraper=False)
    assert second_run.articles_inserted == 0
    assert db_session.query(Article).count() == 2


def test_scraper_handles_405_as_permanent_and_robots_timeout_as_transient():
    from app.services.news_pipeline import _is_permanent_extraction_block

    session = MagicMock()
    robots_ok = MagicMock()
    robots_ok.status_code = 200
    robots_ok.text = "User-agent: *\nAllow: /"

    block_405 = MagicMock()
    block_405.status_code = 405

    def side_405(url, **_kwargs):
        if url.endswith("/robots.txt"):
            return robots_ok
        return block_405

    session.get.side_effect = side_405
    scraper = WebScraper(session=session, resolve_dns=False, delay_seconds=0, max_retries=2)
    res_405 = scraper.scrape("https://bbc.co.uk/news/blocked-405")
    assert res_405.extraction_status == "failed"
    assert res_405.retry_count == 0
    assert _is_permanent_extraction_block(res_405.error_message) is True

    # Transient timeout fetching robots.txt must NOT permanently blacklist future scrapes
    flaky_session = MagicMock()
    ok_html = MagicMock()
    ok_html.status_code = 200
    ok_html.headers = {"Content-Type": "text/html"}
    ok_html.encoding = "utf-8"
    ok_html.iter_content.return_value = [
        b"<html><head><title>Recovered</title></head><body><article><p>Clean editorial body paragraph with sufficient length to validate cleanly.</p></article></body></html>"
    ]
    ok_html.raise_for_status = MagicMock()

    flaky_session.get.side_effect = [
        requests.Timeout("robots.txt timed out"),
        robots_ok,
        ok_html,
    ]
    flaky_scraper = WebScraper(session=flaky_session, resolve_dns=False, delay_seconds=0)
    first = flaky_scraper.scrape("https://bbc.co.uk/news/recovered-1")
    assert first.extraction_status == "failed"
    assert _is_permanent_extraction_block(first.error_message) is False

    second = flaky_scraper.scrape("https://bbc.co.uk/news/recovered-1")
    assert second.extraction_status == "enriched"


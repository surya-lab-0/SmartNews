from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import logging
import re
import time
from typing import Any

from bs4 import BeautifulSoup
import feedparser
import requests

from app.config import get_settings
from app.utils.encoding import repair_mojibake_text

logger = logging.getLogger(__name__)

USER_AGENT = "AuvyrixBot/1.0 (+https://auvyrix.local/about; RSS Collector)"


@dataclass(frozen=True)
class RSSFeedSource:
    name: str
    url: str
    category: str
    region: str = "global"
    language: str = "en"


# Configurable RSS source registry covering all 9 Auvyrix categories.
DEFAULT_RSS_SOURCES: list[RSSFeedSource] = [
    RSSFeedSource(
        name="BBC Technology",
        url="https://feeds.bbci.co.uk/news/technology/rss.xml",
        category="Technology",
        region="global",
    ),
    RSSFeedSource(
        name="The Verge",
        url="https://www.theverge.com/rss/index.xml",
        category="Technology",
        region="global",
    ),
    RSSFeedSource(
        name="MIT Technology Review",
        url="https://www.technologyreview.com/feed/",
        category="Artificial Intelligence",
        region="global",
    ),
    RSSFeedSource(
        name="TechCrunch AI",
        url="https://techcrunch.com/category/artificial-intelligence/feed/",
        category="Artificial Intelligence",
        region="global",
    ),
    RSSFeedSource(
        name="BBC Science & Environment",
        url="https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        category="Science",
        region="global",
    ),
    RSSFeedSource(
        name="ScienceDaily",
        url="https://www.sciencedaily.com/rss/all.xml",
        category="Science",
        region="global",
    ),
    RSSFeedSource(
        name="BBC Business",
        url="https://feeds.bbci.co.uk/news/business/rss.xml",
        category="Business",
        region="global",
    ),
    RSSFeedSource(
        name="The Hindu Business",
        url="https://www.thehindu.com/business/feeder/default.rss",
        category="Business",
        region="india",
    ),
    RSSFeedSource(
        name="BBC Sport",
        url="https://feeds.bbci.co.uk/sport/rss.xml",
        category="Sports",
        region="global",
    ),
    RSSFeedSource(
        name="The Hindu Sport",
        url="https://www.thehindu.com/sport/feeder/default.rss",
        category="Sports",
        region="india",
    ),
    RSSFeedSource(
        name="BBC Politics",
        url="https://feeds.bbci.co.uk/news/politics/rss.xml",
        category="Politics",
        region="global",
    ),
    RSSFeedSource(
        name="The Hindu National",
        url="https://www.thehindu.com/news/national/feeder/default.rss",
        category="Indian News",
        region="india",
    ),
    RSSFeedSource(
        name="Indian Express India",
        url="https://indianexpress.com/section/india/feed/",
        category="Indian News",
        region="india",
    ),
    RSSFeedSource(
        name="BBC World",
        url="https://feeds.bbci.co.uk/news/world/rss.xml",
        category="World News",
        region="global",
    ),
    RSSFeedSource(
        name="BBC Education",
        url="https://feeds.bbci.co.uk/news/education/rss.xml",
        category="Education",
        region="global",
    ),
    RSSFeedSource(
        name="The Hindu Education",
        url="https://www.thehindu.com/education/feeder/default.rss",
        category="Education",
        region="india",
    ),
]


@dataclass
class RawRSSArticle:
    title: str
    url: str
    source: str
    summary: str | None
    author: str | None
    published_at: datetime | None
    seed_category: str
    region: str = "global"
    language: str = "en"
    image_url: str | None = None
    feed_name: str | None = None
    feed_url: str | None = None
    updated_at_source: datetime | None = None


@dataclass
class RSSFeedLogItem:
    feed_name: str
    feed_url: str
    primary_category: str
    status: str  # "success" | "failed" | "empty"
    articles_discovered: int = 0
    retry_count: int = 0
    http_status: int | None = None
    error_message: str | None = None
    duration_ms: int = 0


@dataclass
class RSSCollectionReport:
    feeds_checked: int = 0
    feeds_succeeded: int = 0
    feeds_failed: int = 0
    unavailable_feeds: list[dict[str, str]] = field(default_factory=list)
    feed_logs: list[RSSFeedLogItem] = field(default_factory=list)
    articles: list[RawRSSArticle] = field(default_factory=list)


def _extract_rss_image_url(entry: Any, raw_summary: str | None) -> str | None:
    def _valid_img(url_candidate: Any) -> str | None:
        if not url_candidate:
            return None
        text = str(url_candidate).strip()
        if text.startswith("http://") or text.startswith("https://"):
            return text[:2048]
        return None

    media_content = entry.get("media_content") if isinstance(entry, dict) else getattr(entry, "media_content", None)
    if isinstance(media_content, list):
        for item in media_content:
            if isinstance(item, dict):
                found = _valid_img(item.get("url"))
                if found:
                    return found

    media_thumb = entry.get("media_thumbnail") if isinstance(entry, dict) else getattr(entry, "media_thumbnail", None)
    if isinstance(media_thumb, list):
        for item in media_thumb:
            if isinstance(item, dict):
                found = _valid_img(item.get("url"))
                if found:
                    return found

    enclosures = entry.get("enclosures") if isinstance(entry, dict) else getattr(entry, "enclosures", None)
    if isinstance(enclosures, list):
        for item in enclosures:
            if isinstance(item, dict):
                mime = str(item.get("type") or "").lower()
                if not mime or mime.startswith("image/"):
                    found = _valid_img(item.get("href") or item.get("url"))
                    if found:
                        return found

    if raw_summary and "<img" in raw_summary.lower():
        soup = BeautifulSoup(raw_summary, "html.parser")
        img = soup.find("img")
        if img and img.get("src"):
            return _valid_img(img.get("src"))

    return None


def clean_html_text(raw_text: str | None) -> str | None:
    if not raw_text:
        return None
    soup = BeautifulSoup(raw_text, "html.parser")
    text = html.unescape(soup.get_text(separator=" "))
    repaired = repair_mojibake_text(text) or text
    cleaned = re.sub(r"\s+", " ", repaired).strip()
    return cleaned or None


def _parse_entry_dt(entry: Any, tuple_attrs: tuple[str, ...], str_attrs: tuple[str, ...]) -> datetime | None:
    for time_attr in tuple_attrs:
        parsed_tuple = entry.get(time_attr) if isinstance(entry, dict) else getattr(entry, time_attr, None)
        if parsed_tuple:
            try:
                return datetime(*parsed_tuple[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                pass

    for str_attr in str_attrs:
        raw_str = entry.get(str_attr) if isinstance(entry, dict) else getattr(entry, str_attr, None)
        if raw_str:
            try:
                dt = parsedate_to_datetime(str(raw_str))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except (TypeError, ValueError):
                try:
                    dt = datetime.fromisoformat(str(raw_str).replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    return dt.astimezone(timezone.utc)
                except ValueError:
                    continue
    return None


def parse_rss_datetime(entry: Any) -> datetime | None:
    """Parse publisher's publication timestamp strictly without fabricating from discovery time."""
    # Check raw string/explicit key presence first so feedparser's updated->published fallback doesn't leak
    if isinstance(entry, dict) and not any(k in entry for k in ("published", "pubDate")):
        return None
    return _parse_entry_dt(entry, ("published_parsed",), ("published", "pubDate"))


def parse_rss_updated_datetime(entry: Any) -> datetime | None:
    """Parse publisher's source-update timestamp separately when provided."""
    return _parse_entry_dt(entry, ("updated_parsed",), ("updated",))


class RSSCollector:
    TRANSIENT_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}

    def __init__(
        self,
        sources: list[RSSFeedSource] | None = None,
        timeout: int | None = None,
        max_articles_per_feed: int | None = None,
        session: requests.Session | None = None,
        max_retries: int | None = None,
        retry_delay_seconds: float = 0.5,
    ) -> None:
        settings = get_settings()
        self.sources = sources if sources is not None else DEFAULT_RSS_SOURCES
        self.timeout = timeout if timeout is not None else settings.rss_request_timeout
        self.max_articles_per_feed = (
            max_articles_per_feed
            if max_articles_per_feed is not None
            else settings.max_articles_per_feed
        )
        self.session = session or requests.Session()
        self._custom_session = session is not None
        self.max_retries = max_retries if max_retries is not None else settings.rss_max_retries
        self.retry_delay_seconds = retry_delay_seconds

    def _fetch_feed_with_retry(
        self,
        source: RSSFeedSource,
        session_override: requests.Session | None = None,
    ) -> tuple[list[RawRSSArticle], int, int | None]:
        last_exc: Exception | None = None
        last_status: int | None = None
        active_session = session_override or self.session

        for attempt in range(self.max_retries + 1):
            try:
                response = active_session.get(
                    source.url,
                    timeout=self.timeout,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
                    },
                )
                raw_status = getattr(response, "status_code", None)
                last_status = raw_status if isinstance(raw_status, int) and not isinstance(raw_status, bool) else None
                if last_status in self.TRANSIENT_HTTP_STATUSES and attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds * (2**attempt))
                    continue
                response.raise_for_status()
                articles = self._parse_feed_response(source, response.content)
                return articles, attempt, last_status
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds * (2**attempt))
                    continue
                raise
            except requests.HTTPError as exc:
                last_exc = exc
                resp_obj = getattr(exc, "response", None)
                raw_err_status = getattr(resp_obj, "status_code", last_status)
                status_code = raw_err_status if isinstance(raw_err_status, int) and not isinstance(raw_err_status, bool) else last_status
                if status_code in self.TRANSIENT_HTTP_STATUSES and attempt < self.max_retries:
                    time.sleep(self.retry_delay_seconds * (2**attempt))
                    continue
                raise

        if last_exc:
            raise last_exc
        return [], 0, last_status

    def _parse_feed_response(self, source: RSSFeedSource, raw_content: bytes) -> list[RawRSSArticle]:
        parsed = feedparser.parse(raw_content)
        entries = getattr(parsed, "entries", []) or []
        if getattr(parsed, "bozo", False) and not entries:
            bozo_exc = getattr(parsed, "bozo_exception", None)
            raise ValueError(f"Invalid RSS feed content: {bozo_exc}")

        feed_title = (
            getattr(getattr(parsed, "feed", None), "title", None)
            or source.name
        )

        collected: list[RawRSSArticle] = []
        for entry in entries[: self.max_articles_per_feed]:
            title = clean_html_text(entry.get("title"))
            url = (entry.get("link") or "").strip()
            if not title or not url:
                continue

            if not (url.startswith("http://") or url.startswith("https://")):
                continue

            raw_summary = (
                entry.get("summary")
                or entry.get("description")
                or (
                    entry.get("content", [{}])[0].get("value")
                    if isinstance(entry.get("content"), list) and entry.get("content")
                    else None
                )
            )
            summary = clean_html_text(raw_summary)
            if summary and len(summary) > 1000:
                summary = summary[:997].rstrip() + "..."

            author = clean_html_text(entry.get("author"))
            publisher = source.name
            if isinstance(entry.get("source"), dict) and entry["source"].get("title"):
                publisher = clean_html_text(entry["source"]["title"]) or source.name
            elif feed_title and source.name.startswith("Google News"):
                publisher = source.name

            image_url = _extract_rss_image_url(entry, raw_summary)

            collected.append(
                RawRSSArticle(
                    title=title[:500],
                    url=url[:2048],
                    source=publisher[:160],
                    summary=summary,
                    author=author[:160] if author else None,
                    published_at=parse_rss_datetime(entry),
                    updated_at_source=parse_rss_updated_datetime(entry),
                    seed_category=source.category,
                    region=source.region,
                    language=source.language,
                    image_url=image_url,
                    feed_name=source.name,
                    feed_url=source.url,
                )
            )
        return collected

    def fetch_feed(self, source: RSSFeedSource) -> list[RawRSSArticle]:
        articles, _retries, _status = self._fetch_feed_with_retry(source)
        return articles

    def _collect_source(
        self, source: RSSFeedSource
    ) -> tuple[bool, list[RawRSSArticle], RSSFeedLogItem, dict[str, str] | None]:
        started = time.monotonic()
        try:
            if self._custom_session:
                articles, retry_count, http_status = self._fetch_feed_with_retry(source)
            else:
                with requests.Session() as thread_session:
                    articles, retry_count, http_status = self._fetch_feed_with_retry(
                        source, session_override=thread_session
                    )
            duration_ms = int((time.monotonic() - started) * 1000)
            status = "success" if articles else "empty"
            logger.info(
                "RSS feed '%s' (%s) yielded %d articles",
                source.name,
                source.category,
                len(articles),
            )
            return (
                True,
                articles,
                RSSFeedLogItem(
                    feed_name=source.name,
                    feed_url=source.url,
                    primary_category=source.category,
                    status=status,
                    articles_discovered=len(articles),
                    retry_count=retry_count,
                    http_status=http_status,
                    duration_ms=duration_ms,
                ),
                None,
            )
        except Exception as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            resp_obj = getattr(exc, "response", None)
            raw_code = getattr(resp_obj, "status_code", None)
            status_code = raw_code if isinstance(raw_code, int) and not isinstance(raw_code, bool) else None
            logger.warning(
                "RSS feed unavailable '%s' (%s): %s",
                source.name,
                source.url,
                exc,
            )
            return (
                False,
                [],
                RSSFeedLogItem(
                    feed_name=source.name,
                    feed_url=source.url,
                    primary_category=source.category,
                    status="failed",
                    articles_discovered=0,
                    retry_count=self.max_retries,
                    http_status=status_code,
                    error_message=str(exc)[:1000],
                    duration_ms=duration_ms,
                ),
                {
                    "name": source.name,
                    "url": source.url,
                    "category": source.category,
                    "error": str(exc),
                },
            )

    def collect_all(self) -> RSSCollectionReport:
        report = RSSCollectionReport()
        # Use concurrent fetches in production (isolated Session per thread) while keeping mocked sessions sequential.
        if not self._custom_session and len(self.sources) > 1:
            workers = min(8, len(self.sources))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                outcomes = list(pool.map(self._collect_source, self.sources))
        else:
            outcomes = [self._collect_source(source) for source in self.sources]

        for ok, articles, log_item, failed_info in outcomes:
            report.feeds_checked += 1
            report.feed_logs.append(log_item)
            if ok:
                report.feeds_succeeded += 1
                report.articles.extend(articles)
            else:
                report.feeds_failed += 1
                if failed_info is not None:
                    report.unavailable_feeds.append(failed_info)
        return report

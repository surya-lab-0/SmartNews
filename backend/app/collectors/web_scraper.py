from dataclasses import dataclass, field
from datetime import datetime, timezone
import ipaddress
import logging
import re
import socket
import time
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from readability import Document as ReadabilityDocument
import requests
import trafilatura

from app.config import get_settings
from app.utils.encoding import decode_http_body, repair_mojibake_text

logger = logging.getLogger(__name__)

USER_AGENT = "AuvyrixBot/1.0 (+https://auvyrix.local/about; Editorial Enrichment)"
MAX_REDIRECT_HOPS = 5

DEFAULT_APPROVED_DOMAINS: tuple[str, ...] = (
    "bbc.co.uk",
    "bbc.com",
    "arstechnica.com",
    "technologyreview.com",
    "sciencedaily.com",
    "thehindu.com",
    "indianexpress.com",
    "espn.com",
    "npr.org",
    "reuters.com",
    "apnews.com",
    "livemint.com",
    "ndtv.com",
    "edweek.org",
    "insidehighered.com",
    "nature.com",
    "news.google.com",
    "techcrunch.com",
    "theverge.com",
    "wired.com",
    "spectrum.ieee.org",
)


@dataclass
class ScrapedArticleData:
    title: str | None = None
    summary: str | None = None
    content: str | None = None
    author: str | None = None
    publisher: str | None = None
    published_at: datetime | None = None
    canonical_url: str | None = None
    image_url: str | None = None
    extraction_status: str = "enriched"
    extraction_method: str = "trafilatura"
    extracted_at: datetime | None = None
    retry_count: int = 0
    error_message: str | None = None
    attempt_logs: list[dict[str, Any]] = field(default_factory=list)


BOILERPLATE_PHRASES = (
    "enable javascript",
    "please turn on cookies",
    "accept all cookies",
    "subscribe to continue reading",
    "already a subscriber",
    "access denied",
    "403 forbidden",
    "just a moment...",
    "checking your browser",
)


def is_valid_extracted_content(text: str | None, min_chars: int = 40, min_words: int = 6) -> bool:
    if not text:
        return False
    cleaned = text.strip()
    if len(cleaned) < min_chars:
        return False
    words = cleaned.split()
    if len(words) < min_words:
        return False
    lowered = cleaned.lower()
    if len(cleaned) < 250 and any(phrase in lowered for phrase in BOILERPLATE_PHRASES):
        return False
    return True


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def is_approved_domain(hostname: str, approved_domains: tuple[str, ...]) -> bool:
    host = hostname.lower().rstrip(".")
    for domain in approved_domains:
        d = domain.lower().lstrip(".")
        if host == d or host.endswith(f".{d}"):
            return True
    return False


def validate_safe_public_url(
    url: str,
    approved_domains: tuple[str, ...] = DEFAULT_APPROVED_DOMAINS,
    resolve_dns: bool = True,
) -> tuple[bool, str]:
    """Validate scheme, approved domain, and non-private IP targets (SSRF protection)."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Malformed URL"

    if parsed.scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: {parsed.scheme}"

    hostname = parsed.hostname
    if not hostname:
        return False, "Missing hostname"

    lowered = hostname.lower()
    if lowered in ("localhost", "localhost.localdomain") or lowered.endswith(".local") or lowered.endswith(".internal"):
        return False, f"Blocked local hostname: {hostname}"

    # Reject raw IP literals that are non-public
    try:
        literal_ip = ipaddress.ip_address(lowered)
        if _is_forbidden_ip(literal_ip):
            return False, f"Blocked private/internal IP literal: {hostname}"
    except ValueError:
        pass

    if approved_domains and not is_approved_domain(lowered, approved_domains):
        return False, f"Domain is not in approved publisher list: {hostname}"

    if resolve_dns:
        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            return False, f"DNS resolution failed for {hostname}: {exc}"

        for entry in addr_info:
            ip_str = entry[4][0]
            try:
                ip_obj = ipaddress.ip_address(ip_str)
                if _is_forbidden_ip(ip_obj):
                    return False, f"Blocked internal network resolution for {hostname}"
            except ValueError:
                return False, f"Invalid resolved IP for {hostname}"

    return True, ""


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    cleaned = value.strip()
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _clean_text(text: str | None) -> str | None:
    if not text:
        return None
    repaired = repair_mojibake_text(text) or text
    normalized = re.sub(r"\s+", " ", repaired).strip()
    return normalized or None


class WebScraper:
    TRANSIENT_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}
    PERMANENT_BLOCK_STATUSES = {401, 402, 403, 404, 405, 410, 451}

    def __init__(
        self,
        approved_domains: tuple[str, ...] = DEFAULT_APPROVED_DOMAINS,
        timeout: int | None = None,
        max_bytes: int | None = None,
        delay_seconds: float | None = None,
        session: requests.Session | None = None,
        resolve_dns: bool = True,
        check_robots: bool = True,
        max_retries: int | None = None,
        retry_delay_seconds: float = 0.5,
    ) -> None:
        settings = get_settings()
        self.approved_domains = approved_domains
        self.timeout = timeout if timeout is not None else settings.scraper_request_timeout
        self.max_bytes = max_bytes if max_bytes is not None else settings.scraper_max_bytes
        self.delay_seconds = (
            delay_seconds if delay_seconds is not None else settings.scraper_delay_seconds
        )
        self.session = session or requests.Session()
        self.resolve_dns = resolve_dns
        self.check_robots = check_robots
        self.max_retries = max_retries if max_retries is not None else settings.scraper_max_retries
        self.retry_delay_seconds = retry_delay_seconds
        self._robots_cache: dict[str, RobotFileParser | None] = {}
        self._last_request_ts: float = 0.0

    def _respect_rate_limit(self) -> None:
        if self.delay_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_ts
        if self._last_request_ts > 0 and elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def _check_robots_policy(self, url: str) -> tuple[bool, str | None]:
        if not self.check_robots:
            return True, None
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            robots_url = f"{origin}/robots.txt"
            ok, reason = validate_safe_public_url(
                robots_url,
                approved_domains=self.approved_domains,
                resolve_dns=self.resolve_dns,
            )
            if not ok:
                self._robots_cache[origin] = None
                return False, reason or "Blocked by robots.txt policy"

            rp = RobotFileParser()
            try:
                resp = self.session.get(
                    robots_url,
                    timeout=min(self.timeout, 5),
                    headers={"User-Agent": USER_AGENT},
                    allow_redirects=False,
                )
                if resp.status_code == 200:
                    rp.parse(resp.text.splitlines())
                    self._robots_cache[origin] = rp
                elif resp.status_code in (401, 403):
                    # Restricted robots.txt -> do not scrape
                    self._robots_cache[origin] = None
                    return False, f"Blocked by robots.txt policy (HTTP {resp.status_code})"
                else:
                    # 404/405/missing robots.txt -> allowed with rate limiting
                    rp.parse([])
                    self._robots_cache[origin] = rp
            except Exception as exc:
                # Do not permanently cache transient network/timeout failures across future attempts
                return False, f"Transient error checking robots.txt: {exc}"

        cached = self._robots_cache[origin]
        if cached is None:
            return False, "Blocked by robots.txt policy"
        if not cached.can_fetch(USER_AGENT, url):
            return False, "Blocked by robots.txt policy"
        return True, None

    def is_allowed_by_robots(self, url: str) -> bool:
        allowed, _reason = self._check_robots_policy(url)
        return allowed

    def _fetch_html_safely(self, start_url: str) -> tuple[str | None, str | None, str | None]:
        """Fetch HTML following only validated safe redirects with a strict byte limit."""
        current_url = start_url
        for _hop in range(MAX_REDIRECT_HOPS + 1):
            is_safe, reason = validate_safe_public_url(
                current_url,
                approved_domains=self.approved_domains,
                resolve_dns=self.resolve_dns,
            )
            if not is_safe:
                return None, None, reason

            allowed_robots, robots_reason = self._check_robots_policy(current_url)
            if not allowed_robots:
                return None, None, robots_reason or "Blocked by robots.txt policy"

            self._respect_rate_limit()
            resp = self.session.get(
                current_url,
                timeout=self.timeout,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                },
                allow_redirects=False,
                stream=True,
            )

            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                resp.close()
                if not location:
                    return None, None, "Redirect missing Location header"
                current_url = urljoin(current_url, location)
                continue

            if resp.status_code in self.PERMANENT_BLOCK_STATUSES:
                resp.close()
                return None, None, f"Access restricted by publisher (HTTP {resp.status_code})"

            if resp.status_code in self.TRANSIENT_HTTP_STATUSES:
                code = resp.status_code
                resp.close()
                raise requests.HTTPError(f"Transient HTTP {code}", response=resp)

            resp.raise_for_status()

            content_type = (resp.headers.get("Content-Type") or "").lower()
            if content_type and "html" not in content_type and "xml" not in content_type:
                resp.close()
                return None, None, f"Unsupported content type: {content_type}"

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=16384):
                if not chunk:
                    continue
                total += len(chunk)
                if total > self.max_bytes:
                    chunks.append(chunk[: max(0, self.max_bytes - (total - len(chunk)))])
                    break
                chunks.append(chunk)
            resp.close()

            raw_bytes = b"".join(chunks)
            html_body = decode_http_body(
                raw_bytes,
                content_type=resp.headers.get("Content-Type"),
            )
            return html_body, current_url, None

        return None, None, "Exceeded maximum redirect hops"

    @staticmethod
    def _strip_noise_elements(soup: BeautifulSoup) -> None:
        for tag in soup(
            ["script", "style", "noscript", "iframe", "nav", "footer", "aside", "header", "form", "svg"]
        ):
            tag.decompose()
        for noisy in soup.select(
            ".advertisement, .ad-container, .cookie-banner, .cookie-consent, .newsletter-signup, [role='navigation'], [aria-label*='cookie' i]"
        ):
            noisy.decompose()

    @classmethod
    def _extract_with_trafilatura(cls, html_body: str) -> tuple[str | None, str | None]:
        try:
            extracted = trafilatura.extract(
                html_body,
                include_comments=False,
                include_tables=False,
                favor_precision=True,
            )
            cleaned = _clean_text(extracted)
            if is_valid_extracted_content(cleaned):
                return cleaned, None
            return None, "Trafilatura returned empty or too-short content"
        except Exception as exc:
            return None, f"Trafilatura error: {exc}"

    @classmethod
    def _extract_with_readability(cls, html_body: str) -> tuple[str | None, str | None, str | None]:
        try:
            doc = ReadabilityDocument(html_body)
            readable_title = _clean_text(doc.short_title() or doc.title())
            summary_html = doc.summary(html_partial=True)
            sub_soup = BeautifulSoup(summary_html, "html.parser")
            cls._strip_noise_elements(sub_soup)
            paragraphs = [
                _clean_text(p.get_text(" "))
                for p in sub_soup.find_all(["p", "li", "h2", "h3"])
            ]
            joined = _clean_text(" ".join(p for p in paragraphs if p)) or _clean_text(
                sub_soup.get_text(" ")
            )
            if is_valid_extracted_content(joined):
                return joined, readable_title, None
            return None, readable_title, "Readability returned empty or too-short content"
        except Exception as exc:
            return None, None, f"Readability error: {exc}"

    @classmethod
    def _extract_with_beautifulsoup(cls, soup: BeautifulSoup) -> tuple[str | None, str | None]:
        try:
            working_soup = BeautifulSoup(str(soup), "html.parser")
            cls._strip_noise_elements(working_soup)
            container = working_soup.find("article") or working_soup.find("main") or working_soup.body or working_soup
            paragraphs = [
                _clean_text(p.get_text(" "))
                for p in container.find_all("p")
            ]
            substantial_paragraphs = [p for p in paragraphs if p and len(p) >= 25]
            joined = _clean_text(" ".join(substantial_paragraphs)) or _clean_text(
                container.get_text(" ")
            )
            if is_valid_extracted_content(joined):
                return joined, None
            return None, "BeautifulSoup returned empty or too-short content"
        except Exception as exc:
            return None, f"BeautifulSoup error: {exc}"

    def extract_from_html(
        self,
        html_body: str,
        page_url: str,
        rss_summary: str | None = None,
    ) -> ScrapedArticleData:
        if not html_body or not html_body.strip():
            return ScrapedArticleData(
                summary=rss_summary[:1000] if rss_summary else None,
                canonical_url=page_url[:2048] if page_url else None,
                extraction_status="rss_only" if rss_summary else "failed",
                extraction_method="rss_fallback" if rss_summary else "failed",
                extracted_at=datetime.now(timezone.utc),
                error_message="Empty HTML response",
            )

        soup = BeautifulSoup(html_body, "html.parser")

        def meta_content(*selectors: tuple[str, str]) -> str | None:
            for attr, val in selectors:
                tag = soup.find("meta", attrs={attr: val})
                if tag and tag.get("content"):
                    cleaned = _clean_text(tag["content"])
                    if cleaned:
                        return cleaned
            return None

        title = (
            meta_content(("property", "og:title"), ("name", "twitter:title"))
            or (_clean_text(soup.title.string) if soup.title and soup.title.string else None)
        )
        summary = meta_content(
            ("property", "og:description"),
            ("name", "description"),
            ("name", "twitter:description"),
        )
        author = meta_content(
            ("name", "author"),
            ("property", "article:author"),
            ("name", "byl"),
        )
        publisher = meta_content(
            ("property", "og:site_name"),
            ("name", "application-name"),
        )
        image_url = meta_content(
            ("property", "og:image"),
            ("name", "twitter:image"),
            ("name", "twitter:image:src"),
        )
        if image_url:
            image_url = urljoin(page_url, image_url)
            if not (image_url.startswith("http://") or image_url.startswith("https://")):
                image_url = None

        published_at = _parse_iso_datetime(
            meta_content(
                ("property", "article:published_time"),
                ("name", "pubdate"),
                ("name", "publishdate"),
                ("itemprop", "datePublished"),
            )
        )

        canonical_tag = soup.find("link", rel=lambda v: v and "canonical" in v)
        canonical_url = (
            canonical_tag.get("href").strip()
            if canonical_tag and canonical_tag.get("href")
            else page_url
        )
        if canonical_url:
            canonical_url = urljoin(page_url, canonical_url)
            ok, _ = validate_safe_public_url(
                canonical_url,
                approved_domains=self.approved_domains,
                resolve_dns=False,
            )
            if not ok:
                canonical_url = page_url

        # Multi-strategy extraction chain:
        # 1. Trafilatura -> 2. Readability-lxml -> 3. BeautifulSoup -> 4. RSS fallback
        attempt_logs: list[dict[str, Any]] = []
        content_excerpt: str | None = None
        extraction_method = "rss_fallback"
        extraction_status = "enriched"
        error_notes: list[str] = []

        # 1. Trafilatura
        traf_text, traf_err = self._extract_with_trafilatura(html_body)
        attempt_logs.append(
            {
                "strategy": "trafilatura",
                "status": "success" if traf_text else "failed",
                "content_length": len(traf_text or ""),
                "error_message": traf_err,
            }
        )
        if traf_text:
            content_excerpt = traf_text
            extraction_method = "trafilatura"
        else:
            if traf_err:
                error_notes.append(traf_err)
            # 2. Readability-lxml
            read_text, read_title, read_err = self._extract_with_readability(html_body)
            if not title and read_title and read_title != "[no-title]":
                title = read_title
            attempt_logs.append(
                {
                    "strategy": "readability",
                    "status": "success" if read_text else "failed",
                    "content_length": len(read_text or ""),
                    "error_message": read_err,
                }
            )
            if read_text:
                content_excerpt = read_text
                extraction_method = "readability"
            else:
                if read_err:
                    error_notes.append(read_err)
                # 3. BeautifulSoup semantic fallback
                bs_text, bs_err = self._extract_with_beautifulsoup(soup)
                attempt_logs.append(
                    {
                        "strategy": "beautifulsoup",
                        "status": "success" if bs_text else "failed",
                        "content_length": len(bs_text or ""),
                        "error_message": bs_err,
                    }
                )
                if bs_text:
                    content_excerpt = bs_text
                    extraction_method = "beautifulsoup"
                else:
                    if bs_err:
                        error_notes.append(bs_err)
                    # 4. RSS metadata fallback
                    fallback_summary = _clean_text(rss_summary) or summary
                    attempt_logs.append(
                        {
                            "strategy": "rss_fallback",
                            "status": "success" if fallback_summary else "failed",
                            "content_length": len(fallback_summary or ""),
                            "error_message": None if fallback_summary else "No RSS summary fallback available",
                        }
                    )
                    if fallback_summary:
                        summary = fallback_summary
                        extraction_method = "rss_fallback"
                        extraction_status = "rss_only"
                    else:
                        extraction_method = "failed"
                        extraction_status = "failed"

        if content_excerpt and len(content_excerpt) > 1500:
            content_excerpt = content_excerpt[:1497].rstrip() + "..."

        if not summary and content_excerpt:
            summary = content_excerpt[:350].rstrip() + (
                "..." if len(content_excerpt) > 350 else ""
            )

        return ScrapedArticleData(
            title=title[:500] if title else None,
            summary=summary[:1000] if summary else None,
            content=content_excerpt,
            author=author[:160] if author else None,
            publisher=publisher[:160] if publisher else None,
            published_at=published_at,
            canonical_url=canonical_url[:2048] if canonical_url else None,
            image_url=image_url[:2048] if image_url else None,
            extraction_status=extraction_status,
            extraction_method=extraction_method,
            extracted_at=datetime.now(timezone.utc),
            error_message="; ".join(error_notes) if extraction_method in ("rss_fallback", "failed") and error_notes else None,
            attempt_logs=attempt_logs,
        )

    def scrape(self, url: str, rss_summary: str | None = None) -> ScrapedArticleData:
        attempt = 0
        last_error: str | None = None
        while attempt <= self.max_retries:
            try:
                html_body, final_url, block_reason = self._fetch_html_safely(url)
                if block_reason or not html_body or not final_url:
                    logger.info("Skipping/failed scrape for %s: %s", url, block_reason)
                    return ScrapedArticleData(
                        summary=rss_summary[:1000] if rss_summary else None,
                        extraction_status="failed",
                        extraction_method="rss_fallback" if rss_summary else "failed",
                        extracted_at=datetime.now(timezone.utc),
                        retry_count=attempt,
                        error_message=block_reason or "Empty HTML response",
                        attempt_logs=[
                            {
                                "strategy": "http_fetch",
                                "status": "failed",
                                "content_length": 0,
                                "error_message": block_reason or "Empty HTML response",
                            }
                        ],
                    )
                result = self.extract_from_html(html_body, final_url, rss_summary=rss_summary)
                result.retry_count = attempt
                return result
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
                resp_obj = getattr(exc, "response", None)
                status_code = getattr(resp_obj, "status_code", None)
                is_transient = isinstance(exc, (requests.Timeout, requests.ConnectionError)) or (
                    status_code in self.TRANSIENT_HTTP_STATUSES
                )
                last_error = "Request timed out" if isinstance(exc, requests.Timeout) else str(exc)
                if is_transient and attempt < self.max_retries:
                    attempt += 1
                    time.sleep(self.retry_delay_seconds * (2 ** (attempt - 1)))
                    continue
                logger.warning("Scrape failed for %s after %d attempts: %s", url, attempt + 1, last_error)
                return ScrapedArticleData(
                    summary=rss_summary[:1000] if rss_summary else None,
                    extraction_status="failed",
                    extraction_method="rss_fallback" if rss_summary else "failed",
                    extracted_at=datetime.now(timezone.utc),
                    retry_count=attempt,
                    error_message=last_error,
                    attempt_logs=[
                        {
                            "strategy": "http_fetch",
                            "status": "failed",
                            "content_length": 0,
                            "error_message": last_error,
                        }
                    ],
                )
            except requests.RequestException as exc:
                logger.warning("Scrape HTTP error for %s: %s", url, exc)
                return ScrapedArticleData(
                    summary=rss_summary[:1000] if rss_summary else None,
                    extraction_status="failed",
                    extraction_method="rss_fallback" if rss_summary else "failed",
                    extracted_at=datetime.now(timezone.utc),
                    retry_count=attempt,
                    error_message=str(exc),
                )
            except Exception as exc:
                logger.warning("Unexpected scrape error for %s: %s", url, exc)
                return ScrapedArticleData(
                    summary=rss_summary[:1000] if rss_summary else None,
                    extraction_status="failed",
                    extraction_method="rss_fallback" if rss_summary else "failed",
                    extracted_at=datetime.now(timezone.utc),
                    retry_count=attempt,
                    error_message=f"Unexpected extraction error: {exc}",
                )

        return ScrapedArticleData(
            summary=rss_summary[:1000] if rss_summary else None,
            extraction_status="failed",
            extraction_method="rss_fallback" if rss_summary else "failed",
            extracted_at=datetime.now(timezone.utc),
            retry_count=attempt,
            error_message=last_error or "Max retries exceeded",
        )

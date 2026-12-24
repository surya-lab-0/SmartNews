from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import threading

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.collectors.rss_collector import RSSCollector, RawRSSArticle
from app.collectors.web_scraper import WebScraper
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.models.article import Article, ArticleCategory
from app.models.logs import CollectionLog, ExtractionAttemptLog, FeedCollectionLog
from app.services.categorizer import BaseCategorizer, CategoryPrediction, RuleBasedCategorizer
from app.services.deduplicator import (
    find_duplicate_match,
    merge_article_metadata,
    normalize_url,
)
from app.services.importance_scorer import (
    evaluate_article_importance,
    evaluate_global_qualification,
)
from app.services.quality_validator import evaluate_article_quality

logger = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    collection_log_id: int
    feeds_checked: int
    feeds_succeeded: int
    feeds_failed: int
    articles_found: int
    articles_inserted: int
    articles_updated: int
    extraction_failures: int
    fallback_count: int
    duplicates_detected: int
    qualified_articles: int
    status: str
    unavailable_feeds: list[dict[str, str]] = field(default_factory=list)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


PERMANENT_BLOCK_PATTERNS = (
    "blocked by robots.txt policy",
    "http 401",
    "http 402",
    "http 403",
    "http 404",
    "http 405",
    "405 client error",
    "http 410",
    "http 451",
    "not in approved publisher list",
    "blocked local hostname",
    "blocked private",
    "blocked internal network",
    "unsupported url scheme",
    "unsupported content type",
)


def _is_permanent_extraction_block(error_message: str | None) -> bool:
    if not error_message:
        return False
    lowered = error_message.lower()
    return any(pat in lowered for pat in PERMANENT_BLOCK_PATTERNS)


def _compute_next_retry(now_ts: datetime, retry_count: int, settings) -> datetime | None:
    if retry_count >= settings.retry_queue_max_attempts:
        return None
    delay_minutes = settings.retry_backoff_base_minutes * (2 ** max(0, retry_count - 1))
    return now_ts + timedelta(minutes=delay_minutes)


_PIPELINE_LOCK = threading.Lock()


class NewsCollectionPipeline:
    def __init__(
        self,
        rss_collector: RSSCollector | None = None,
        web_scraper: WebScraper | None = None,
        categorizer: BaseCategorizer | None = None,
        max_scrapes_per_run: int | None = None,
    ) -> None:
        settings = get_settings()
        self.rss_collector = rss_collector or RSSCollector()
        self.web_scraper = web_scraper or WebScraper()
        self.categorizer = categorizer or RuleBasedCategorizer()
        self.max_scrapes_per_run = (
            max_scrapes_per_run
            if max_scrapes_per_run is not None
            else settings.max_scrapes_per_run
        )

    def _attach_categories(
        self,
        db: Session,
        article: Article,
        predictions: list[CategoryPrediction],
        category_map: dict,
        *,
        flush_changes: bool = True,
    ) -> None:
        state = sa_inspect(article)
        if "categories" not in state.unloaded:
            db_links = list(article.categories)
        else:
            db_links = (
                db.query(ArticleCategory)
                .filter(ArticleCategory.article_id == article.id)
                .all()
            )
        existing_links: dict[int, ArticleCategory] = {
            link.category_id: link for link in db_links
        }
        # Also include uncommitted ArticleCategory rows in db.new (autoflush=False)
        for pending in db.new:
            if isinstance(pending, ArticleCategory) and pending.article_id == article.id:
                existing_links[pending.category_id] = pending

        for pred in predictions:
            cat = category_map.get(pred.category)
            if not cat:
                continue
            if cat.id in existing_links:
                link = existing_links[cat.id]
                if pred.confidence > link.confidence:
                    link.confidence = pred.confidence
                if pred.is_primary:
                    link.is_primary = True
            else:
                new_link = ArticleCategory(
                    article_id=article.id,
                    category_id=cat.id,
                    confidence=pred.confidence,
                    is_primary=pred.is_primary,
                )
                db.add(new_link)
                existing_links[cat.id] = new_link
        if flush_changes:
            db.flush()

    def _score_and_qualify_article(
        self,
        article: Article,
        categories: list[str],
        category_confidence: float,
    ) -> None:
        quality = evaluate_article_quality(
            title=article.title,
            url=article.url,
            content=article.content,
            summary=article.summary,
            published_at=article.published_at,
            publisher=article.publisher or article.source,
            author=article.author,
            categories=categories,
        )
        article.quality_score = quality.score
        article.quality_status = quality.status
        article.missing_fields_json = quality.missing_fields_json()

        importance = evaluate_article_importance(
            title=article.title,
            summary=article.summary,
            content=article.content,
            publisher=article.publisher or article.source,
            published_at=article.published_at,
            discovered_at=article.discovered_at,
            category_confidence=category_confidence,
            matched_category_count=len(categories),
            quality_score=quality.score,
            coverage_count=article.coverage_count,
            is_duplicate=article.is_duplicate,
        )
        article.importance_score = importance.importance_score
        article.importance_level = importance.importance_level
        article.impact_score = importance.impact_score
        article.novelty_score = importance.novelty_score
        article.source_credibility_score = importance.source_credibility_score
        article.relevance_score = importance.relevance_score
        article.timeliness_score = importance.timeliness_score
        article.coverage_score = importance.coverage_score
        article.importance_reason = importance.reason
        article.category_confidence = category_confidence

        qualification = evaluate_global_qualification(
            quality_score=quality.score,
            quality_status=quality.status,
            importance_score=importance.importance_score,
            is_duplicate=article.is_duplicate,
        )
        article.is_qualified = qualification.is_qualified
        article.qualification_reason = qualification.reason

    def _record_scrape_attempts(
        self,
        db: Session,
        collection_log_id: int,
        article: Article | None,
        article_url: str,
        scraped,
    ) -> None:
        attempts = getattr(scraped, "attempt_logs", None) or []
        retry_count = int(getattr(scraped, "retry_count", 0) or 0)
        if not attempts:
            status_val = "success" if getattr(scraped, "extraction_status", "failed") == "enriched" else "failed"
            strategy_val = getattr(scraped, "extraction_method", None) or "trafilatura"
            content_val = getattr(scraped, "content", None) or ""
            db.add(
                ExtractionAttemptLog(
                    collection_log_id=collection_log_id,
                    article_id=article.id if article else None,
                    article_url=article_url[:2048],
                    strategy=strategy_val[:32],
                    status=status_val,
                    content_length=len(content_val),
                    retry_count=retry_count,
                    error_message=getattr(scraped, "error_message", None),
                )
            )
            return

        for att in attempts:
            db.add(
                ExtractionAttemptLog(
                    collection_log_id=collection_log_id,
                    article_id=article.id if article else None,
                    article_url=article_url[:2048],
                    strategy=str(att.get("strategy", "unknown"))[:32],
                    status=str(att.get("status", "failed"))[:24],
                    content_length=int(att.get("content_length", 0) or 0),
                    retry_count=retry_count,
                    error_message=att.get("error_message"),
                )
            )

    def _scrape_item(self, raw_item: RawRSSArticle):
        try:
            return self.web_scraper.scrape(raw_item.url, rss_summary=raw_item.summary)
        except TypeError:
            # Compatibility with simple mocked scrapers accepting only (url,)
            return self.web_scraper.scrape(raw_item.url)

    def run(self, db: Session, enrich_via_scraper: bool = True) -> PipelineResult:
        with _PIPELINE_LOCK:
            return self._run_locked(db, enrich_via_scraper=enrich_via_scraper)

    def _run_locked(self, db: Session, enrich_via_scraper: bool = True) -> PipelineResult:
        settings = get_settings()
        category_map = ensure_default_categories(db)
        started_at = datetime.now(timezone.utc)

        # Clean up any orphaned 'running' collection logs left by an abrupt serverless timeout.
        stale_cutoff = started_at - timedelta(minutes=5)
        stale_runs = (
            db.query(CollectionLog)
            .filter(
                CollectionLog.collection_status == "running",
                CollectionLog.started_at < stale_cutoff,
            )
            .all()
        )
        for stale in stale_runs:
            stale.collection_status = "failed"
            stale.completed_at = started_at
            if not stale.error_message:
                stale.error_message = "Timed out or interrupted before completion."

        log = CollectionLog(
            started_at=started_at,
            collection_status="running",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        log_id = log.id

        articles_inserted = 0
        articles_updated = 0
        extraction_failures = 0
        fallback_count = 0
        duplicates_detected = 0
        qualified_articles = 0
        scrapes_attempted = 0
        seen_batch_urls: set[str] = set()

        try:
            rss_report = self.rss_collector.collect_all()

            for feed_item in getattr(rss_report, "feed_logs", []) or []:
                db.add(
                    FeedCollectionLog(
                        collection_log_id=log.id,
                        feed_name=feed_item.feed_name[:160],
                        feed_url=feed_item.feed_url[:2048],
                        primary_category=feed_item.primary_category[:80],
                        status=feed_item.status[:24],
                        articles_discovered=feed_item.articles_discovered,
                        retry_count=feed_item.retry_count,
                        http_status=feed_item.http_status,
                        error_message=feed_item.error_message,
                        duration_ms=feed_item.duration_ms,
                    )
                )

            # Bulk preload existing URLs and recent candidates (2 queries total vs ~1,500 per-article WAN round-trips)
            batch_canonicals = list(
                dict.fromkeys(
                    normalize_url(raw.url)[:2048]
                    for raw in rss_report.articles
                    if getattr(raw, "url", None)
                )
            )
            preloaded_by_url: dict[str, Article] = {}
            for chunk_start in range(0, len(batch_canonicals), 250):
                chunk = batch_canonicals[chunk_start : chunk_start + 250]
                matched = (
                    db.query(Article)
                    .options(joinedload(Article.categories).joinedload(ArticleCategory.category))
                    .filter(Article.canonical_url.in_(chunk))
                    .all()
                )
                for art in matched:
                    preloaded_by_url[art.canonical_url] = art

            preloaded_candidates = (
                db.query(Article)
                .options(joinedload(Article.categories).joinedload(ArticleCategory.category))
                .order_by(Article.fetched_at.desc())
                .limit(250)
                .all()
            )
            for art in preloaded_candidates:
                preloaded_by_url.setdefault(art.canonical_url, art)

            for raw_item in rss_report.articles:
                canonical = normalize_url(raw_item.url)
                if canonical in seen_batch_urls:
                    duplicates_detected += 1
                    continue
                seen_batch_urls.add(canonical)

                now_ts = datetime.now(timezone.utc)
                published_utc = _ensure_utc(raw_item.published_at)
                updated_source_utc = _ensure_utc(getattr(raw_item, "updated_at_source", None))
                dup_match = find_duplicate_match(
                    db,
                    canonical_url=canonical[:2048],
                    title=raw_item.title,
                    publisher=raw_item.source,
                    summary=raw_item.summary,
                    published_at=published_utc,
                    title_threshold=settings.dedup_title_similarity_threshold,
                    content_threshold=settings.dedup_content_similarity_threshold,
                    preloaded_by_url=preloaded_by_url,
                    preloaded_candidates=preloaded_candidates,
                )

                # Same URL or same-publisher duplicate -> merge missing metadata without duplicating or unnecessary re-scrape
                if dup_match and (dup_match.level == "exact_url" or dup_match.same_publisher):
                    duplicates_detected += 1
                    existing = dup_match.matched_article
                    existing.last_checked_at = now_ts
                    scraped = None
                    scraped_summary = None
                    scraped_content = None
                    scraped_author = None
                    scraped_image = getattr(raw_item, "image_url", None)
                    scraped_pub = None
                    scraped_status = None
                    scraped_method = None

                    due_for_retry = existing.next_retry_at is None or _ensure_utc(existing.next_retry_at) <= now_ts
                    if (
                        enrich_via_scraper
                        and not existing.is_permanently_blocked
                        and existing.extraction_status in ("discovered", "rss_only")
                        and existing.retry_count < settings.retry_queue_max_attempts
                        and due_for_retry
                        and scrapes_attempted < self.max_scrapes_per_run
                    ):
                        scrapes_attempted += 1
                        scraped = self._scrape_item(raw_item)
                        sc_err = getattr(scraped, "error_message", None)
                        sc_status = getattr(scraped, "extraction_status", "failed")
                        if sc_status == "failed":
                            extraction_failures += 1
                            existing.extraction_error = sc_err
                            existing.retry_count = max(existing.retry_count + 1, int(getattr(scraped, "retry_count", 0) or 0))
                            if _is_permanent_extraction_block(sc_err):
                                existing.is_permanently_blocked = True
                                existing.next_retry_at = None
                            else:
                                existing.next_retry_at = _compute_next_retry(now_ts, existing.retry_count, settings)
                            fallback_count += 1
                        elif sc_status == "rss_only":
                            fallback_count += 1
                            scraped_summary = getattr(scraped, "summary", None)
                            scraped_image = getattr(scraped, "image_url", None) or scraped_image
                            existing.extraction_error = sc_err
                            existing.retry_count = max(existing.retry_count + 1, int(getattr(scraped, "retry_count", 0) or 0))
                            existing.next_retry_at = _compute_next_retry(now_ts, existing.retry_count, settings)
                        else:
                            scraped_summary = getattr(scraped, "summary", None)
                            scraped_content = getattr(scraped, "content", None)
                            scraped_author = getattr(scraped, "author", None)
                            scraped_image = getattr(scraped, "image_url", None) or scraped_image
                            scraped_pub = _ensure_utc(getattr(scraped, "published_at", None))
                            scraped_status = sc_status
                            scraped_method = getattr(scraped, "extraction_method", "trafilatura")
                            existing.extracted_at = getattr(scraped, "extracted_at", None) or now_ts
                            existing.extraction_error = None
                            existing.next_retry_at = None
                            if scraped_method in ("readability", "beautifulsoup"):
                                fallback_count += 1
                        self._record_scrape_attempts(db, log.id, existing, raw_item.url, scraped)

                    updated = merge_article_metadata(
                        existing,
                        title=raw_item.title,
                        summary=scraped_summary or raw_item.summary,
                        content=scraped_content,
                        author=scraped_author or raw_item.author,
                        image_url=scraped_image,
                        published_at=scraped_pub or published_utc,
                        updated_at_source=updated_source_utc,
                        extraction_status=scraped_status,
                        extraction_method=scraped_method,
                    )
                    predictions = self.categorizer.categorize_with_confidence(
                        title=existing.title,
                        summary=existing.summary,
                        content=existing.content,
                        seed_category=raw_item.seed_category,
                        region=raw_item.region,
                    )
                    self._attach_categories(
                        db, existing, predictions, category_map, flush_changes=False
                    )
                    cat_names = [p.category for p in predictions]
                    top_conf = predictions[0].confidence if predictions else 0.5
                    self._score_and_qualify_article(existing, cat_names, top_conf)
                    if updated:
                        articles_updated += 1
                    continue

                # New article path (or independent publisher covering same event)
                title = raw_item.title
                summary = raw_item.summary
                content = None
                author = raw_item.author
                source = raw_item.source
                image_url = getattr(raw_item, "image_url", None)
                published_at = published_utc
                extraction_status = "discovered"
                extraction_method = "rss_fallback"
                extraction_error = None
                extracted_at = None
                retry_count = 0
                next_retry_at = now_ts if not enrich_via_scraper else None
                is_permanently_blocked = False
                pending_scraped = None

                if enrich_via_scraper and scrapes_attempted < self.max_scrapes_per_run:
                    scrapes_attempted += 1
                    pending_scraped = self._scrape_item(raw_item)
                    retry_count = int(getattr(pending_scraped, "retry_count", 0) or 0)
                    sc_status = getattr(pending_scraped, "extraction_status", "failed")
                    sc_err = getattr(pending_scraped, "error_message", None)
                    if sc_status == "failed":
                        extraction_failures += 1
                        fallback_count += 1
                        extraction_status = "rss_only"
                        extraction_method = "rss_fallback"
                        extraction_error = sc_err
                        extracted_at = getattr(pending_scraped, "extracted_at", None)
                        retry_count = max(1, retry_count)
                        if _is_permanent_extraction_block(sc_err):
                            is_permanently_blocked = True
                            next_retry_at = None
                        else:
                            next_retry_at = _compute_next_retry(now_ts, retry_count, settings)
                    elif sc_status == "rss_only":
                        fallback_count += 1
                        if getattr(pending_scraped, "title", None):
                            title = pending_scraped.title
                        if getattr(pending_scraped, "summary", None):
                            summary = pending_scraped.summary
                        if getattr(pending_scraped, "image_url", None):
                            image_url = pending_scraped.image_url
                        extraction_status = "rss_only"
                        extraction_method = "rss_fallback"
                        extraction_error = sc_err
                        extracted_at = getattr(pending_scraped, "extracted_at", None)
                        retry_count = max(1, retry_count)
                        next_retry_at = _compute_next_retry(now_ts, retry_count, settings)
                    else:
                        if getattr(pending_scraped, "title", None):
                            title = pending_scraped.title
                        if getattr(pending_scraped, "summary", None):
                            summary = pending_scraped.summary
                        content = getattr(pending_scraped, "content", None)
                        if getattr(pending_scraped, "author", None):
                            author = pending_scraped.author
                        if getattr(pending_scraped, "publisher", None) and source.startswith("Google News"):
                            source = pending_scraped.publisher
                        if getattr(pending_scraped, "image_url", None):
                            image_url = pending_scraped.image_url
                        if getattr(pending_scraped, "published_at", None) and published_at is None:
                            published_at = _ensure_utc(pending_scraped.published_at)
                        sc_canonical = getattr(pending_scraped, "canonical_url", None)
                        if sc_canonical:
                            normalized_scraped = normalize_url(sc_canonical)[:2048]
                            dupe_by_canonical = preloaded_by_url.get(normalized_scraped) or (
                                db.query(Article)
                                .filter(Article.canonical_url == normalized_scraped)
                                .first()
                            )
                            if dupe_by_canonical is None:
                                canonical = normalized_scraped
                        extraction_status = "enriched"
                        extraction_method = getattr(pending_scraped, "extraction_method", None) or "trafilatura"
                        extracted_at = getattr(pending_scraped, "extracted_at", None) or now_ts
                        next_retry_at = None
                        if extraction_method in ("readability", "beautifulsoup"):
                            fallback_count += 1
                elif enrich_via_scraper:
                    # Scrape budget reached for this cycle -> queue cleanly for extraction retry
                    next_retry_at = now_ts

                # Re-check cross-publisher duplicate after extraction if we gained richer content/title
                if dup_match is None and content:
                    dup_match = find_duplicate_match(
                        db,
                        canonical_url=canonical[:2048],
                        title=title,
                        publisher=source,
                        content=content,
                        summary=summary,
                        published_at=published_at,
                        title_threshold=settings.dedup_title_similarity_threshold,
                        content_threshold=settings.dedup_content_similarity_threshold,
                        preloaded_by_url=preloaded_by_url,
                        preloaded_candidates=preloaded_candidates,
                    )

                is_duplicate = False
                duplicate_of_id = None
                duplicate_reason = None
                if dup_match and dup_match.level == "exact_url":
                    duplicates_detected += 1
                    continue
                if dup_match and not dup_match.same_publisher:
                    duplicates_detected += 1
                    primary_story = dup_match.matched_article
                    # Resolve transitive root primary story
                    if primary_story.duplicate_of_id:
                        root = db.get(Article, primary_story.duplicate_of_id)
                        if root:
                            primary_story = root
                    # Count distinct publishers independently covering this event
                    existing_sib_pubs = {
                        (primary_story.publisher or primary_story.source or "").strip().lower()
                    }
                    sibs = (
                        db.query(Article)
                        .filter(Article.duplicate_of_id == primary_story.id)
                        .all()
                    )
                    for sib in sibs:
                        existing_sib_pubs.add((sib.publisher or sib.source or "").strip().lower())
                    if source.strip().lower() not in existing_sib_pubs:
                        primary_story.coverage_count += 1
                        prim_cats = [
                            link.category.category_name
                            for link in primary_story.categories
                            if link.category
                        ] or [raw_item.seed_category]
                        self._score_and_qualify_article(
                            primary_story,
                            prim_cats,
                            primary_story.category_confidence or 0.72,
                        )
                    is_duplicate = True
                    duplicate_of_id = primary_story.id
                    duplicate_reason = dup_match.level

                predictions = self.categorizer.categorize_with_confidence(
                    title=title,
                    summary=summary,
                    content=content,
                    seed_category=raw_item.seed_category,
                    region=raw_item.region,
                )
                cat_names = [p.category for p in predictions]
                top_conf = predictions[0].confidence if predictions else 0.5

                seen_batch_urls.add(canonical[:2048])
                now_ts = datetime.now(timezone.utc)
                article = Article(
                    title=title[:500],
                    url=raw_item.url[:2048],
                    original_url=raw_item.url[:2048],
                    canonical_url=canonical[:2048],
                    source=source[:160],
                    publisher=source[:160],
                    author=author[:160] if author else None,
                    summary=summary,
                    description=summary,
                    content=content,
                    image_url=image_url[:2048] if image_url else None,
                    published_at=published_at,
                    updated_at_source=updated_source_utc,
                    discovered_at=now_ts,
                    fetched_at=now_ts,
                    extracted_at=extracted_at,
                    last_checked_at=now_ts,
                    created_at=now_ts,
                    is_date_known=(published_at is not None),
                    extraction_status=extraction_status,
                    extraction_method=extraction_method[:32],
                    extraction_error=extraction_error,
                    retry_count=retry_count,
                    next_retry_at=next_retry_at,
                    is_permanently_blocked=is_permanently_blocked,
                    is_duplicate=is_duplicate,
                    duplicate_of_id=duplicate_of_id,
                    duplicate_reason=duplicate_reason,
                )
                try:
                    with db.begin_nested():
                        db.add(article)
                        db.flush()
                except IntegrityError:
                    duplicates_detected += 1
                    continue

                self._attach_categories(
                    db, article, predictions, category_map, flush_changes=False
                )
                preloaded_by_url[article.canonical_url] = article
                preloaded_candidates.insert(0, article)
                self._score_and_qualify_article(article, cat_names, top_conf)
                if article.is_qualified:
                    qualified_articles += 1
                if pending_scraped is not None:
                    self._record_scrape_attempts(db, log.id, article, raw_item.url, pending_scraped)
                articles_inserted += 1

            # Process retry queue for previously discovered/incomplete articles with remaining scrape budget
            if enrich_via_scraper and scrapes_attempted < self.max_scrapes_per_run:
                retry_now = datetime.now(timezone.utc)
                retry_candidates = (
                    db.query(Article)
                    .filter(
                        Article.is_permanently_blocked.is_(False),
                        Article.extraction_status.in_(("discovered", "rss_only")),
                        Article.retry_count < settings.retry_queue_max_attempts,
                        Article.next_retry_at.is_not(None),
                        Article.next_retry_at <= retry_now,
                        ~Article.canonical_url.in_(seen_batch_urls) if seen_batch_urls else True,
                    )
                    .order_by(Article.next_retry_at.asc())
                    .limit(max(0, self.max_scrapes_per_run - scrapes_attempted))
                    .all()
                )
                for queued in retry_candidates:
                    scrapes_attempted += 1
                    queued.last_checked_at = retry_now
                    try:
                        scraped = self.web_scraper.scrape(queued.url, rss_summary=queued.summary)
                    except TypeError:
                        scraped = self.web_scraper.scrape(queued.url)
                    sc_status = getattr(scraped, "extraction_status", "failed")
                    sc_err = getattr(scraped, "error_message", None)
                    self._record_scrape_attempts(db, log.id, queued, queued.url, scraped)
                    if sc_status == "enriched":
                        merge_article_metadata(
                            queued,
                            title=getattr(scraped, "title", None),
                            summary=getattr(scraped, "summary", None),
                            content=getattr(scraped, "content", None),
                            author=getattr(scraped, "author", None),
                            image_url=getattr(scraped, "image_url", None),
                            published_at=_ensure_utc(getattr(scraped, "published_at", None)),
                            extraction_status="enriched",
                            extraction_method=getattr(scraped, "extraction_method", None) or "trafilatura",
                        )
                        queued.extracted_at = getattr(scraped, "extracted_at", None) or retry_now
                        queued.extraction_error = None
                        queued.next_retry_at = None
                        cat_names = [link.category.category_name for link in queued.categories if link.category] or ["World News"]
                        self._score_and_qualify_article(queued, cat_names, queued.category_confidence or 0.7)
                        articles_updated += 1
                    else:
                        if sc_status == "failed":
                            extraction_failures += 1
                        queued.retry_count = (queued.retry_count or 0) + 1
                        queued.extraction_status = "rss_only"
                        queued.extraction_error = sc_err
                        if _is_permanent_extraction_block(sc_err):
                            queued.is_permanently_blocked = True
                            queued.next_retry_at = None
                        else:
                            queued.next_retry_at = _compute_next_retry(retry_now, queued.retry_count, settings)

            status = "success"
            if rss_report.feeds_failed > 0 and rss_report.feeds_succeeded == 0:
                status = "failed"
            elif rss_report.feeds_failed > 0 or extraction_failures > 0:
                status = "partial_success"

            log.completed_at = datetime.now(timezone.utc)
            log.feeds_checked = rss_report.feeds_checked
            log.feeds_succeeded = rss_report.feeds_succeeded
            log.feeds_failed = rss_report.feeds_failed
            log.articles_found = len(rss_report.articles)
            log.articles_inserted = articles_inserted
            log.extraction_failures = extraction_failures
            log.fallback_count = fallback_count
            log.duplicates_detected = duplicates_detected
            log.qualified_articles = qualified_articles
            log.collection_status = status
            if rss_report.unavailable_feeds:
                failed_names = ", ".join(item["name"] for item in rss_report.unavailable_feeds)
                log.error_message = f"Unavailable feeds: {failed_names}"

            db.commit()

            return PipelineResult(
                collection_log_id=log.id,
                feeds_checked=rss_report.feeds_checked,
                feeds_succeeded=rss_report.feeds_succeeded,
                feeds_failed=rss_report.feeds_failed,
                articles_found=len(rss_report.articles),
                articles_inserted=articles_inserted,
                articles_updated=articles_updated,
                extraction_failures=extraction_failures,
                fallback_count=fallback_count,
                duplicates_detected=duplicates_detected,
                qualified_articles=qualified_articles,
                status=status,
                unavailable_feeds=rss_report.unavailable_feeds,
            )
        except Exception as exc:
            logger.exception("Collection pipeline failed unexpectedly")
            db.rollback()
            failed_log = db.get(CollectionLog, log_id)
            if failed_log is not None:
                failed_log.completed_at = datetime.now(timezone.utc)
                failed_log.collection_status = "failed"
                failed_log.error_message = str(exc)[:1000]
                db.commit()
            raise

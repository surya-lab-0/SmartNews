from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import threading
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models.article import Article, ArticleCategory
from app.models.logs import EmailDeliveryLog, NewsletterLog, NewsletterSelectionLog
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.services.categorizer import RuleBasedCategorizer
from app.services.deduplicator import compute_title_similarity, normalize_title
from app.services.email_service import EmailService
from app.services.importance_scorer import (
    evaluate_article_importance,
    evaluate_global_qualification,
)
from app.services.quality_validator import evaluate_article_quality
from app.services.subscriber_service import SubscriberService

logger = logging.getLogger(__name__)

_ACTIVE_GENERATION_LOCK = threading.Lock()
_ACTIVE_GENERATION_COUNT = 0


def is_newsletter_generation_active() -> bool:
    with _ACTIVE_GENERATION_LOCK:
        return _ACTIVE_GENERATION_COUNT > 0


@contextmanager
def _track_active_generation():
    global _ACTIVE_GENERATION_COUNT
    with _ACTIVE_GENERATION_LOCK:
        _ACTIVE_GENERATION_COUNT += 1
    try:
        yield
    finally:
        with _ACTIVE_GENERATION_LOCK:
            _ACTIVE_GENERATION_COUNT = max(0, _ACTIVE_GENERATION_COUNT - 1)

IMPORTANCE_RANK = {
    "CRITICAL": 4,
    "HIGH": 3,
    "MEDIUM": 2,
    "LOW": 1,
}

IMPORTANCE_LABELS = {
    "CRITICAL": "Breaking & Critical",
    "HIGH": "High Importance",
    "MEDIUM": "Key Update",
    "LOW": "Brief",
}


@dataclass
class NewsletterBatchReport:
    frequency: str
    period_start: datetime
    period_end: datetime
    subscribers_targeted: int = 0
    newsletters_sent: int = 0
    newsletters_skipped_empty: int = 0
    newsletters_skipped_duplicate: int = 0
    newsletters_failed: int = 0


@dataclass
class SelectionResult:
    sections: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    total_selected: int = 0


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_delivery_period(
    frequency: str,
    now_utc: datetime | None = None,
    tz_name: str = "Asia/Kolkata",
) -> tuple[datetime, datetime]:
    """Compute exact Asia/Kolkata half-open publication window [period_start, period_end) returned in UTC.

    - daily: rolling 24 hours ending at the latest scheduled daily delivery timestamp (06:30 IST).
    - weekly: previous 7 days ending at the latest scheduled weekly delivery timestamp (Monday 07:00 IST).
    - monthly: previous full calendar month [1st 00:00 IST of prev month, 1st 00:00 IST of current edition month).
    """
    settings = get_settings()
    tz = ZoneInfo(tz_name)
    now_local = (now_utc or datetime.now(timezone.utc)).astimezone(tz)

    if frequency == "daily":
        sched_today = now_local.replace(
            hour=settings.daily_newsletter_hour,
            minute=settings.daily_newsletter_minute,
            second=0,
            microsecond=0,
        )
        period_end_local = sched_today if now_local >= sched_today else sched_today - timedelta(days=1)
        period_start_local = period_end_local - timedelta(days=1)
        return period_start_local.astimezone(timezone.utc), period_end_local.astimezone(timezone.utc)

    if frequency == "weekly":
        day_map = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
        target_wd = day_map.get(settings.weekly_newsletter_day.lower()[:3], 0)
        days_since = (now_local.weekday() - target_wd) % 7
        period_end_local = (now_local - timedelta(days=days_since)).replace(
            hour=settings.weekly_newsletter_hour,
            minute=settings.weekly_newsletter_minute,
            second=0,
            microsecond=0,
        )
        if period_end_local > now_local:
            period_end_local -= timedelta(days=7)
        period_start_local = period_end_local - timedelta(days=7)
        return period_start_local.astimezone(timezone.utc), period_end_local.astimezone(timezone.utc)

    if frequency == "monthly":
        this_month_1st = now_local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        scheduled_this_month = now_local.replace(
            day=min(28, settings.monthly_newsletter_day),
            hour=settings.monthly_newsletter_hour,
            minute=settings.monthly_newsletter_minute,
            second=0,
            microsecond=0,
        )
        if now_local >= scheduled_this_month:
            period_end_local = this_month_1st
        else:
            # Before monthly scheduled cutoff on day 1, anchor to prior month's edition boundary
            prev_last_day = this_month_1st - timedelta(days=1)
            period_end_local = prev_last_day.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev_month_last = period_end_local - timedelta(days=1)
        period_start_local = prev_month_last.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return period_start_local.astimezone(timezone.utc), period_end_local.astimezone(timezone.utc)

    raise ValueError(f"Unsupported delivery frequency: {frequency}")


PERIOD_HEADINGS = {
    "daily": "Highlights of the Day",
    "weekly": "Highlights of the Week",
    "monthly": "Highlights of the Month",
}

CATEGORY_DESCRIPTIONS = {
    "Technology": "Today's technology developments, platforms, and cybersecurity updates",
    "Artificial Intelligence": "AI research breakthroughs, foundation models, and regulation",
    "Science": "Scientific discoveries, space exploration, climate, and medicine",
    "Business": "Markets, economic policy, startups, and corporate strategy",
    "Sports": "Major tournaments, match highlights, and international athletics",
    "Politics": "Governance, legislation, diplomacy, and public policy",
    "Education": "Universities, academic policy, research, and learning",
    "Indian News": "Key national developments and policy news across India",
    "World News": "Global affairs and international reporting",
}


def _clean_summary_text(raw_text: str | None, max_chars: int = 320) -> str | None:
    if not raw_text:
        return None
    import html as _html
    import re as _re

    cleaned = _re.sub(r"<[^>]+>", " ", raw_text)
    cleaned = _html.unescape(cleaned)
    cleaned = _re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    if len(cleaned) <= max_chars:
        return cleaned
    truncated = cleaned[: max_chars - 3].rsplit(" ", 1)[0].rstrip(".,;:- ")
    return f"{truncated}..."


def _build_highlights(sections: list[dict], limit: int = 5) -> list[dict]:
    """Pick top 3-5 unique highest-importance stories across eligible sections."""
    flattened: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    for sec in sections:
        for art in sec.get("articles") or []:
            dedup_key = (art.get("title", "").strip().lower(), art.get("url", "").strip())
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            flattened.append(
                {
                    "category_name": sec["category_name"],
                    "title": art["title"],
                    "source": art["source"],
                    "url": art["url"],
                    "importance_score": art.get("importance_score", 0.0),
                    "importance_rank": IMPORTANCE_RANK.get(art.get("importance_level", "MEDIUM"), 2),
                    "importance_level": art.get("importance_level", "MEDIUM"),
                }
            )
    flattened.sort(
        key=lambda x: (x["importance_rank"], x["importance_score"]),
        reverse=True,
    )
    return flattened[:limit]


class NewsletterService:
    def __init__(self, email_service: EmailService | None = None) -> None:
        self.settings = get_settings()
        self.email_service = email_service or EmailService()
        self.categorizer = RuleBasedCategorizer()

    def _get_subscriber_since_timestamp(
        self,
        db: Session,
        subscriber: Subscriber,
        frequency: str,
        now_utc: datetime,
    ) -> datetime:
        last_success = (
            db.query(NewsletterLog)
            .filter(
                NewsletterLog.subscriber_id == subscriber.id,
                NewsletterLog.delivery_status == "smtp_accepted",
            )
            .order_by(NewsletterLog.sent_at.desc())
            .first()
        )
        if last_success:
            return _as_utc(last_success.sent_at)

        if frequency == "weekly":
            return now_utc - timedelta(days=7)
        if frequency == "monthly":
            return now_utc - timedelta(days=30)
        return now_utc - timedelta(hours=self.settings.initial_article_window_hours)

    def _ensure_article_scored(self, article: Article, now_utc: datetime) -> None:
        """Lazily score any unscored ORM article strictly from article attributes (zero subscriber dependence)."""
        if article.importance_reason is not None or article.importance_score > 0.0:
            return

        cat_names = [link.category.category_name for link in article.categories if link.category]
        if not cat_names:
            cat_names = self.categorizer.categorize(
                title=article.title,
                summary=article.summary,
                content=article.content,
            )
        quality = evaluate_article_quality(
            title=article.title,
            url=article.url,
            content=article.content,
            summary=article.summary,
            published_at=article.published_at,
            publisher=article.publisher or article.source,
            author=article.author,
            categories=cat_names,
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
            discovered_at=article.discovered_at or article.fetched_at,
            category_confidence=article.category_confidence or 0.78,
            matched_category_count=max(1, len(cat_names)),
            quality_score=quality.score,
            coverage_count=article.coverage_count or 1,
            is_duplicate=bool(article.is_duplicate),
            now_utc=now_utc,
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

        qualification = evaluate_global_qualification(
            quality_score=quality.score,
            quality_status=quality.status,
            importance_score=importance.importance_score,
            is_duplicate=bool(article.is_duplicate),
        )
        article.is_qualified = qualification.is_qualified
        article.qualification_reason = qualification.reason

    def build_global_news_pool(
        self,
        db: Session,
        *,
        since_utc: datetime | None = None,
        until_utc: datetime | None = None,
        now_utc: datetime | None = None,
        min_importance_score: float | None = None,
        min_quality_score: float | None = None,
        grace_hours: float | None = None,
    ) -> tuple[list[Article], list[dict]]:
        """Stage 1: Qualify & rank articles in exact publication time window independently of subscriber counts."""
        ref_now = now_utc or datetime.now(timezone.utc)
        imp_threshold = (
            min_importance_score
            if min_importance_score is not None
            else self.settings.newsletter_min_importance_score
        )
        qual_threshold = (
            min_quality_score
            if min_quality_score is not None
            else self.settings.newsletter_min_quality_score
        )
        grace = (
            grace_hours
            if grace_hours is not None
            else float(self.settings.late_arrival_grace_hours)
        )

        query = db.query(Article).options(
            joinedload(Article.categories).joinedload(ArticleCategory.category)
        )

        # Prefilter conservatively at DB level when time window provided (allowing late-arrival grace evaluation)
        if since_utc is not None:
            lookback = since_utc - timedelta(hours=max(0.0, grace))
            if self.settings.allow_undated_articles_in_newsletter:
                query = query.filter(
                    (Article.published_at.is_not(None) & (Article.published_at >= lookback))
                    | (Article.published_at.is_(None) & (Article.discovered_at >= since_utc))
                )
            else:
                query = query.filter(Article.published_at.is_not(None), Article.published_at >= lookback)

        candidates = query.order_by(Article.published_at.desc().nullslast(), Article.fetched_at.desc()).all()
        scored_candidates: list[Article] = []
        excluded: list[dict] = []

        for art in candidates:
            self._ensure_article_scored(art, ref_now)

            # Enforce strict publication-time window policy (never pretend discovery time is publish time)
            if art.published_at is None or not art.is_date_known:
                if not self.settings.allow_undated_articles_in_newsletter:
                    excluded.append(
                        {
                            "article_id": art.id,
                            "decision": "excluded",
                            "reason": "Excluded: unknown publication date",
                            "importance_score": art.importance_score,
                            "importance_level": art.importance_level,
                            "quality_score": art.quality_score,
                        }
                    )
                    continue
            elif since_utc is not None:
                pub = _as_utc(art.published_at)
                disc = _as_utc(art.discovered_at or art.fetched_at)
                in_primary_window = (
                    (pub >= since_utc) and (until_utc is None or pub < until_utc)
                )
                in_late_arrival_window = False
                if not in_primary_window and until_utc is not None and grace > 0:
                    grace_start = since_utc - timedelta(hours=grace)
                    in_late_arrival_window = (
                        (grace_start <= pub < since_utc)
                        and (since_utc <= disc < until_utc)
                    )
                if not in_primary_window and not in_late_arrival_window:
                    excluded.append(
                        {
                            "article_id": art.id,
                            "decision": "excluded",
                            "reason": "Excluded: outside newsletter publication time window",
                            "importance_score": art.importance_score,
                            "importance_level": art.importance_level,
                            "quality_score": art.quality_score,
                        }
                    )
                    continue

            qualification = evaluate_global_qualification(
                quality_score=art.quality_score,
                quality_status=art.quality_status,
                importance_score=art.importance_score,
                is_duplicate=bool(art.is_duplicate),
                min_quality_score=qual_threshold,
                min_importance_score=imp_threshold,
            )
            art.is_qualified = qualification.is_qualified
            art.qualification_reason = qualification.reason
            if not qualification.is_qualified:
                excluded.append(
                    {
                        "article_id": art.id,
                        "decision": "excluded",
                        "reason": qualification.reason,
                        "importance_score": art.importance_score,
                        "importance_level": art.importance_level,
                        "quality_score": art.quality_score,
                    }
                )
                continue
            scored_candidates.append(art)

        # Global importance-first ranking independent of any subscriber metrics
        scored_candidates.sort(
            key=lambda a: (
                IMPORTANCE_RANK.get(a.importance_level, 1),
                a.importance_score,
                _as_utc(a.published_at or a.fetched_at).timestamp(),
                a.quality_score,
                a.source_credibility_score,
            ),
            reverse=True,
        )

        # Deduplicate near-identical stories globally using token-indexed prefilter for O(N) speed
        deduped_pool: list[Article] = []
        token_index: dict[str, list[Article]] = {}
        seen_norm_titles: set[str] = set()
        for art in scored_candidates:
            norm_t = normalize_title(art.title)
            if norm_t in seen_norm_titles:
                excluded.append(
                    {
                        "article_id": art.id,
                        "decision": "excluded",
                        "reason": "Excluded: near-duplicate story already represented in global pool",
                        "importance_score": art.importance_score,
                        "importance_level": art.importance_level,
                        "quality_score": art.quality_score,
                    }
                )
                continue
            tokens = [tok for tok in norm_t.split() if len(tok) >= 4]
            candidate_counts: dict[int, tuple[Article, int]] = {}
            for tok in tokens:
                for kept in token_index.get(tok, ()):
                    prev = candidate_counts.get(kept.id)
                    candidate_counts[kept.id] = (kept, (prev[1] if prev else 0) + 1)

            nearby_kept = [
                kept
                for kept, shared in candidate_counts.values()
                if shared >= 2 or len(tokens) <= 2
            ]
            if any(
                compute_title_similarity(kept.title, art.title)
                >= self.settings.dedup_title_similarity_threshold
                for kept in nearby_kept
            ):
                excluded.append(
                    {
                        "article_id": art.id,
                        "decision": "excluded",
                        "reason": "Excluded: near-duplicate story already represented in global pool",
                        "importance_score": art.importance_score,
                        "importance_level": art.importance_level,
                        "quality_score": art.quality_score,
                    }
                )
                continue

            seen_norm_titles.add(norm_t)
            deduped_pool.append(art)
            for tok in set(tokens):
                token_index.setdefault(tok, []).append(art)

        return deduped_pool, excluded

    def _serialize_article(
        self,
        art: Article,
        tz: ZoneInfo,
    ) -> dict:
        pub_label = None
        if art.published_at:
            pub_label = _as_utc(art.published_at).astimezone(tz).strftime("%b %d, %Y")
        img = (art.image_url or "").strip()
        valid_image = img if (img.startswith("https://") or img.startswith("http://")) else None
        return {
            "id": art.id,
            "title": art.title,
            "url": art.url,
            "summary": _clean_summary_text(art.summary or art.description),
            "source": art.source,
            "image_url": valid_image,
            "published_label": pub_label,
            "importance_score": round(art.importance_score, 1),
            "importance_level": art.importance_level,
            "importance_label": IMPORTANCE_LABELS.get(art.importance_level, "Key Update"),
            "quality_score": round(art.quality_score, 1),
            "is_rss_fallback": art.extraction_status != "enriched",
        }

    def select_articles_for_subscriber(
        self,
        db: Session,
        subscriber: Subscriber,
        *,
        since_utc: datetime | None,
        until_utc: datetime | None = None,
        now_utc: datetime | None = None,
        exclude_already_delivered: bool = True,
        min_importance_score: float | None = None,
        min_articles: int | None = None,
        max_articles: int | None = None,
        diversify_categories: bool = False,
        precomputed_pool: tuple[list[Article], list[dict]] | None = None,
    ) -> SelectionResult:
        """Stage 2: Select globally qualified articles matching subscriber preferences dynamically (no fixed per-category quota)."""
        ref_now = now_utc or datetime.now(timezone.utc)
        prefs = (
            db.query(SubscriberPreference)
            .filter(SubscriberPreference.subscriber_id == subscriber.id)
            .all()
        )
        if not prefs:
            return SelectionResult()

        pref_map = {pref.category_id: pref.category for pref in prefs if pref.category}
        if not pref_map:
            return SelectionResult()

        if precomputed_pool is not None:
            global_pool, stage1_excluded = precomputed_pool
        else:
            global_pool, stage1_excluded = self.build_global_news_pool(
                db,
                since_utc=since_utc,
                until_utc=until_utc,
                now_utc=ref_now,
                min_importance_score=min_importance_score,
            )

        delivered_map: dict[int, datetime] = {}
        if exclude_already_delivered:
            for row_art_id, row_sent_at in (
                db.query(EmailDeliveryLog.article_id, EmailDeliveryLog.sent_at)
                .filter(
                    EmailDeliveryLog.subscriber_id == subscriber.id,
                    EmailDeliveryLog.article_id.is_not(None),
                    EmailDeliveryLog.delivery_status == "smtp_accepted",
                )
                .all()
            ):
                delivered_map[row_art_id] = _as_utc(row_sent_at)

        decisions: list[dict] = list(stage1_excluded)
        eligible_items: list[tuple[Article, int, float]] = []

        for art in global_pool:
            matching_links = [
                link for link in art.categories if link.category_id in pref_map
            ]
            if not matching_links:
                continue

            if art.id in delivered_map:
                allow_update_recap = (
                    self.settings.cross_frequency_repeat_policy == "allow_major_update"
                    and (art.story_update_count or 0) > 0
                    and art.updated_at_source is not None
                    and _as_utc(art.updated_at_source) > delivered_map[art.id]
                )
                if not allow_update_recap:
                    decisions.append(
                        {
                            "article_id": art.id,
                            "decision": "excluded",
                            "reason": "Excluded: already delivered to this subscriber",
                            "importance_score": art.importance_score,
                            "importance_level": art.importance_level,
                            "quality_score": art.quality_score,
                        }
                    )
                    continue

            # Pick subscriber's highest-confidence preferred category for grouping
            best_link = max(matching_links, key=lambda l: (l.confidence, l.is_primary))
            eligible_items.append((art, best_link.category_id, best_link.confidence))

        # Order globally: CRITICAL -> HIGH -> MEDIUM, then importance_score, freshness, relevance, quality, credibility
        eligible_items.sort(
            key=lambda item: (
                IMPORTANCE_RANK.get(item[0].importance_level, 1),
                item[0].importance_score,
                _as_utc(item[0].published_at or item[0].fetched_at).timestamp(),
                item[2],
                item[0].quality_score,
                item[0].source_credibility_score,
            ),
            reverse=True,
        )

        # Secondary category diversity for Weekly & Monthly reviews within each importance tier
        if diversify_categories and len(eligible_items) > 1:
            diversified: list[tuple[Article, int, float]] = []
            for tier_val in (4, 3, 2, 1):
                tier_items = [
                    it
                    for it in eligible_items
                    if IMPORTANCE_RANK.get(it[0].importance_level, 1) == tier_val
                ]
                if len(tier_items) <= 1:
                    diversified.extend(tier_items)
                    continue
                by_cat: dict[int, list[tuple[Article, int, float]]] = {}
                for it in tier_items:
                    by_cat.setdefault(it[1], []).append(it)
                cat_queues = list(by_cat.values())
                while cat_queues:
                    next_queues = []
                    for q in cat_queues:
                        diversified.append(q.pop(0))
                        if q:
                            next_queues.append(q)
                    cat_queues = next_queues
            eligible_items = diversified

        cap = max_articles if max_articles is not None else self.settings.newsletter_max_articles
        min_target = min_articles if min_articles is not None else self.settings.newsletter_min_articles
        if cap is not None and cap > 0 and min_target is not None:
            min_target = min(min_target, cap)

        if min_target and min_target > 0 and len(eligible_items) < min_target:
            selected_ids = {art.id for art, _, _ in eligible_items}
            selected_titles = [art.title for art, _, _ in eligible_items]
            selected_norm_titles = {normalize_title(t) for t in selected_titles}

            def _try_append_backfill(art: Article) -> bool:
                if len(eligible_items) >= min_target:
                    return False
                if art.id in selected_ids or art.is_duplicate:
                    return False
                if art.published_at is None or not art.is_date_known:
                    if not self.settings.allow_undated_articles_in_newsletter:
                        return False
                elif until_utc is not None and _as_utc(art.published_at) >= until_utc:
                    return False

                matching_links = [
                    link for link in art.categories if link.category_id in pref_map
                ]
                if not matching_links:
                    return False

                if art.id in delivered_map:
                    allow_update_recap = (
                        self.settings.cross_frequency_repeat_policy == "allow_major_update"
                        and (art.story_update_count or 0) > 0
                        and art.updated_at_source is not None
                        and _as_utc(art.updated_at_source) > delivered_map[art.id]
                    )
                    if not allow_update_recap:
                        return False

                norm_t = normalize_title(art.title)
                if norm_t in selected_norm_titles:
                    return False
                if any(
                    compute_title_similarity(existing_t, art.title)
                    >= self.settings.dedup_title_similarity_threshold
                    for existing_t in selected_titles
                ):
                    return False

                best_link = max(matching_links, key=lambda l: (l.confidence, l.is_primary))
                eligible_items.append((art, best_link.category_id, best_link.confidence))
                selected_ids.add(art.id)
                selected_titles.append(art.title)
                selected_norm_titles.add(norm_t)
                return True

            pref_category_ids = list(pref_map.keys())
            cat_candidates = (
                db.query(Article)
                .options(joinedload(Article.categories).joinedload(ArticleCategory.category))
                .filter(
                    Article.is_duplicate.is_(False),
                    Article.categories.any(ArticleCategory.category_id.in_(pref_category_ids)),
                )
                .order_by(Article.published_at.desc().nullslast(), Article.fetched_at.desc())
                .limit(250)
                .all()
            )
            for art in cat_candidates:
                self._ensure_article_scored(art, ref_now)

            imp_thresh = (
                min_importance_score
                if min_importance_score is not None
                else self.settings.newsletter_min_importance_score
            )
            qual_thresh = self.settings.newsletter_min_quality_score

            # Pass 1: extended-lookback globally qualified stories in chosen categories (preserves strict quality & importance standards)
            if since_utc is not None:
                extended_qualified = [
                    art
                    for art in cat_candidates
                    if art.published_at is not None
                    and _as_utc(art.published_at) < since_utc
                    and art.quality_score >= qual_thresh
                    and art.importance_score >= imp_thresh
                ]
                extended_qualified.sort(
                    key=lambda a: (
                        IMPORTANCE_RANK.get(a.importance_level, 1),
                        _as_utc(a.published_at or a.fetched_at).timestamp(),
                        a.importance_score,
                    ),
                    reverse=True,
                )
                for art in extended_qualified:
                    if not _try_append_backfill(art) and len(eligible_items) >= min_target:
                        break

            # Pass 2: high-quality articles near importance threshold (>=45) when strict pool is still < min_target
            if len(eligible_items) < min_target and min_importance_score is None:
                near_threshold = [
                    art
                    for art in cat_candidates
                    if art.published_at is not None
                    and art.quality_score >= max(55.0, qual_thresh)
                    and art.importance_score >= 45.0
                ]
                near_threshold.sort(
                    key=lambda a: (
                        a.importance_score,
                        _as_utc(a.published_at or a.fetched_at).timestamp(),
                    ),
                    reverse=True,
                )
                for art in near_threshold:
                    if not _try_append_backfill(art) and len(eligible_items) >= min_target:
                        break

        tz = ZoneInfo(self.settings.timezone)

        if cap is not None and cap > 0:
            selected_items = eligible_items[:cap]
            truncated_items = eligible_items[cap:]
        else:
            selected_items = eligible_items
            truncated_items = []

        for art, _cat_id, _conf in truncated_items:
            decisions.append(
                {
                    "article_id": art.id,
                    "decision": "excluded",
                    "reason": f"Excluded: global email readability cap ({cap} articles)",
                    "importance_score": art.importance_score,
                    "importance_level": art.importance_level,
                    "quality_score": art.quality_score,
                }
            )

        grouped: dict[int, list[dict]] = {}
        for art, cat_id, _conf in selected_items:
            grouped.setdefault(cat_id, []).append(self._serialize_article(art, tz))
            decisions.append(
                {
                    "article_id": art.id,
                    "decision": "selected",
                    "reason": f"Selected: {art.importance_level} importance ({art.importance_score:.1f}/100)",
                    "importance_score": art.importance_score,
                    "importance_level": art.importance_level,
                    "quality_score": art.quality_score,
                }
            )

        # Preserve section ordering ranked by the top story importance within each category
        sections = [
            {
                "category_name": pref_map[cat_id].category_name,
                "category_description": CATEGORY_DESCRIPTIONS.get(
                    pref_map[cat_id].category_name,
                    f"Latest developments in {pref_map[cat_id].category_name}",
                ),
                "articles": articles,
            }
            for cat_id, articles in grouped.items()
            if articles
        ]
        sections.sort(
            key=lambda sec: (
                IMPORTANCE_RANK.get(sec["articles"][0]["importance_level"], 1),
                sec["articles"][0]["importance_score"],
            ),
            reverse=True,
        )

        return SelectionResult(
            sections=sections,
            decisions=decisions,
            total_selected=len(selected_items),
        )

    def _select_matching_articles(
        self,
        db: Session,
        subscriber: Subscriber,
        since_utc: datetime,
    ) -> list[dict]:
        return self.select_articles_for_subscriber(
            db,
            subscriber,
            since_utc=since_utc,
            exclude_already_delivered=True,
        ).sections

    def _enforce_email_size_safeguard(
        self,
        *,
        subscriber_name: str,
        frequency_label: str,
        period_heading: str,
        newsletter_date: str,
        sections: list[dict],
        unsubscribe_url: str,
        preferences_url: str,
    ) -> list[dict]:
        """Trim lowest-ranked trailing articles only if rendered HTML exceeds max byte budget."""
        max_bytes = self.settings.newsletter_max_html_bytes
        trimmed = [
            {
                "category_name": s["category_name"],
                "category_description": s.get("category_description", ""),
                "articles": list(s["articles"]),
            }
            for s in sections
        ]
        while True:
            highlights = _build_highlights(trimmed)
            html = self.email_service.render_newsletter_html(
                subscriber_name=subscriber_name,
                frequency_label=frequency_label,
                period_heading=period_heading,
                highlights=highlights,
                newsletter_date=newsletter_date,
                sections=trimmed,
                unsubscribe_url=unsubscribe_url,
                preferences_url=preferences_url,
            )
            if len(html.encode("utf-8")) <= max_bytes:
                return trimmed

            total_count = sum(len(s["articles"]) for s in trimmed)
            if total_count <= 1:
                return trimmed

            # Drop lowest importance article across all sections
            lowest_ref: tuple[int, int, float] | None = None
            for s_idx, sec in enumerate(trimmed):
                for a_idx, art in enumerate(sec["articles"]):
                    rank_key = (
                        IMPORTANCE_RANK.get(art.get("importance_level", "MEDIUM"), 2) * 1000.0
                        + float(art.get("importance_score", 0.0))
                    )
                    if lowest_ref is None or rank_key < lowest_ref[2]:
                        lowest_ref = (s_idx, a_idx, rank_key)
            if lowest_ref is None:
                return trimmed
            trimmed[lowest_ref[0]]["articles"].pop(lowest_ref[1])
            trimmed = [s for s in trimmed if s["articles"]]

    def _record_selection_logs(
        self,
        db: Session,
        *,
        newsletter_log_id: int | None,
        subscriber_id: int,
        decisions: list[dict],
    ) -> None:
        for dec in decisions:
            db.add(
                NewsletterSelectionLog(
                    newsletter_log_id=newsletter_log_id,
                    subscriber_id=subscriber_id,
                    article_id=dec.get("article_id"),
                    decision=str(dec.get("decision", "excluded"))[:24],
                    reason=str(dec.get("reason", ""))[:255],
                    importance_score=float(dec.get("importance_score", 0.0)),
                    importance_level=str(dec.get("importance_level", "LOW"))[:24],
                    quality_score=float(dec.get("quality_score", 0.0)),
                )
            )

    def send_test_with_preview(
        self,
        db: Session,
        subscriber: Subscriber,
        *,
        frequency: str = "daily",
    ) -> dict:
        """Select globally qualified & importance-ranked stories for subscriber preview, send via SMTP, and return link preview."""
        now_utc = datetime.now(timezone.utc)
        tz = ZoneInfo(self.settings.timezone)

        # Prefer unseen qualified stories across recent window; if empty for repeat admin testing, include recent qualified stories
        selection = self.select_articles_for_subscriber(
            db,
            subscriber,
            since_utc=now_utc - timedelta(days=7),
            now_utc=now_utc,
            exclude_already_delivered=True,
        )
        if not selection.sections:
            selection = self.select_articles_for_subscriber(
                db,
                subscriber,
                since_utc=None,
                now_utc=now_utc,
                exclude_already_delivered=False,
            )

        sections = selection.sections
        if not sections:
            global_pool, _ = self.build_global_news_pool(db, since_utc=None, now_utc=now_utc)
            if global_pool:
                fallback_cap = self.settings.newsletter_max_articles
                top_articles = (
                    global_pool[:fallback_cap]
                    if fallback_cap and fallback_cap > 0
                    else global_pool
                )
                sections = [
                    {
                        "category_name": "Top Global Stories",
                        "articles": [self._serialize_article(art, tz) for art in top_articles],
                    }
                ]

        newsletter_date = now_utc.astimezone(tz).strftime("%B %d, %Y")
        unsubscribe_url = SubscriberService.build_unsubscribe_url(subscriber.id)
        preferences_url = f"{self.settings.frontend_url.rstrip('/')}/preferences"
        period_heading = PERIOD_HEADINGS.get(frequency, "Highlights of the Day")
        subject = f"Auvyrix {period_heading} — {newsletter_date}"

        if not sections:
            return {
                "smtp_status": "skipped_empty",
                "recipient_email": subscriber.email,
                "frequency": frequency,
                "subject": subject,
                "articles_included": 0,
                "unsubscribe_url": unsubscribe_url,
                "preferences_url": preferences_url,
                "sections": [],
                "error_message": "No qualified articles exist in the database yet.",
            }

        sections = self._enforce_email_size_safeguard(
            subscriber_name=subscriber.full_name,
            frequency_label=frequency.capitalize(),
            period_heading=period_heading,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
        )
        highlights = _build_highlights(sections)

        result = self.email_service.send_newsletter_email(
            to_email=subscriber.email,
            subscriber_name=subscriber.full_name,
            frequency_label=frequency.capitalize(),
            period_heading=period_heading,
            highlights=highlights,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
        )

        article_ids = [art["id"] for sec in sections for art in sec["articles"]]
        for article_id in article_ids:
            existing_delivery = (
                db.query(EmailDeliveryLog)
                .filter(
                    EmailDeliveryLog.subscriber_id == subscriber.id,
                    EmailDeliveryLog.article_id == article_id,
                )
                .first()
            )
            if existing_delivery:
                existing_delivery.sent_at = now_utc
                if result.status == "smtp_accepted":
                    existing_delivery.delivered_at = now_utc
                existing_delivery.delivery_status = result.status
                existing_delivery.error_message = result.error_message
            else:
                db.add(
                    EmailDeliveryLog(
                        subscriber_id=subscriber.id,
                        article_id=article_id,
                        sent_at=now_utc,
                        delivered_at=now_utc if result.status == "smtp_accepted" else None,
                        delivery_status=result.status,
                        error_message=result.error_message,
                    )
                )
        self._record_selection_logs(
            db,
            newsletter_log_id=None,
            subscriber_id=subscriber.id,
            decisions=selection.decisions,
        )
        db.commit()

        return {
            "smtp_status": result.status,
            "recipient_email": subscriber.email,
            "frequency": frequency,
            "subject": subject,
            "articles_included": len(article_ids),
            "unsubscribe_url": unsubscribe_url,
            "preferences_url": preferences_url,
            "sections": sections,
            "error_message": result.error_message,
        }

    def send_to_subscriber(
        self,
        db: Session,
        subscriber: Subscriber,
        *,
        frequency: str,
        period_start: datetime,
        period_end: datetime,
        force_period_bypass: bool = False,
        is_recovered_run: bool = False,
        now_utc: datetime | None = None,
        precomputed_pool: tuple[list[Article], list[dict]] | None = None,
    ) -> str:
        """Send a personalized importance-ranked newsletter to one verified active subscriber."""
        if not subscriber.is_verified or not subscriber.is_active:
            return "skipped_ineligible"

        if not force_period_bypass:
            existing_period_log = (
                db.query(NewsletterLog)
                .filter(
                    NewsletterLog.subscriber_id == subscriber.id,
                    NewsletterLog.frequency == frequency,
                    NewsletterLog.period_start == period_start,
                    NewsletterLog.period_end == period_end,
                    NewsletterLog.delivery_status == "smtp_accepted",
                )
                .first()
            )
            if existing_period_log:
                return "skipped_duplicate"

        ref_now = now_utc or datetime.now(timezone.utc)
        selection = self.select_articles_for_subscriber(
            db,
            subscriber,
            since_utc=period_start,
            until_utc=period_end,
            now_utc=ref_now,
            exclude_already_delivered=True,
            diversify_categories=frequency in ("weekly", "monthly"),
            precomputed_pool=precomputed_pool,
        )
        sections = selection.sections
        selected_count = selection.total_selected
        excluded_count = sum(1 for d in selection.decisions if d.get("decision") == "excluded")

        if not sections:
            nl_log = None
            if not force_period_bypass:
                nl_log = self._upsert_newsletter_log(
                    db,
                    subscriber_id=subscriber.id,
                    frequency=frequency,
                    period_start=period_start,
                    period_end=period_end,
                    delivery_status="skipped_empty",
                    is_recovered_run=is_recovered_run,
                    articles_selected=0,
                    articles_excluded=excluded_count,
                    error_message="No new qualified articles in publication window.",
                )
            self._record_selection_logs(
                db,
                newsletter_log_id=nl_log.id if nl_log else None,
                subscriber_id=subscriber.id,
                decisions=selection.decisions,
            )
            db.commit()
            return "skipped_empty"

        tz = ZoneInfo(self.settings.timezone)
        newsletter_date = ref_now.astimezone(tz).strftime("%B %d, %Y")
        unsubscribe_url = SubscriberService.build_unsubscribe_url(subscriber.id)
        preferences_url = f"{self.settings.frontend_url.rstrip('/')}/preferences"
        period_heading = PERIOD_HEADINGS.get(frequency, "Highlights of the Day")

        sections = self._enforce_email_size_safeguard(
            subscriber_name=subscriber.full_name,
            frequency_label=frequency.capitalize(),
            period_heading=period_heading,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
        )
        highlights = _build_highlights(sections)

        result = self.email_service.send_newsletter_email(
            to_email=subscriber.email,
            subscriber_name=subscriber.full_name,
            frequency_label=frequency.capitalize(),
            period_heading=period_heading,
            highlights=highlights,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
        )

        nl_log = None
        if not force_period_bypass:
            nl_log = self._upsert_newsletter_log(
                db,
                subscriber_id=subscriber.id,
                frequency=frequency,
                period_start=period_start,
                period_end=period_end,
                delivery_status=result.status,
                is_recovered_run=is_recovered_run,
                articles_selected=selected_count,
                articles_excluded=excluded_count,
                error_message=result.error_message,
                auto_commit=False,
            )
            db.flush()

        # Only record EmailDeliveryLog rows with delivery details; do NOT mark failed sends as delivered
        article_ids = [art["id"] for sec in sections for art in sec["articles"]]
        if result.status == "smtp_accepted":
            for article_id in article_ids:
                existing_delivery = (
                    db.query(EmailDeliveryLog)
                    .filter(
                        EmailDeliveryLog.subscriber_id == subscriber.id,
                        EmailDeliveryLog.article_id == article_id,
                    )
                    .first()
                )
                if existing_delivery:
                    existing_delivery.sent_at = ref_now
                    existing_delivery.delivered_at = ref_now
                    existing_delivery.frequency = frequency
                    existing_delivery.period_start = period_start
                    existing_delivery.period_end = period_end
                    existing_delivery.newsletter_log_id = (
                        nl_log.id if nl_log else existing_delivery.newsletter_log_id
                    )
                    existing_delivery.delivery_status = "smtp_accepted"
                    existing_delivery.error_message = None
                else:
                    db.add(
                        EmailDeliveryLog(
                            subscriber_id=subscriber.id,
                            article_id=article_id,
                            newsletter_log_id=nl_log.id if nl_log else None,
                            frequency=frequency,
                            period_start=period_start,
                            period_end=period_end,
                            sent_at=ref_now,
                            delivered_at=ref_now,
                            delivery_status="smtp_accepted",
                            error_message=None,
                        )
                    )

        self._record_selection_logs(
            db,
            newsletter_log_id=nl_log.id if nl_log else None,
            subscriber_id=subscriber.id,
            decisions=selection.decisions,
        )
        db.commit()
        return result.status

    def _upsert_newsletter_log(
        self,
        db: Session,
        *,
        subscriber_id: int,
        frequency: str,
        period_start: datetime,
        period_end: datetime,
        delivery_status: str,
        error_message: str | None,
        is_recovered_run: bool = False,
        articles_selected: int = 0,
        articles_excluded: int = 0,
        auto_commit: bool = True,
    ) -> NewsletterLog:
        existing = (
            db.query(NewsletterLog)
            .filter(
                NewsletterLog.subscriber_id == subscriber_id,
                NewsletterLog.frequency == frequency,
                NewsletterLog.period_start == period_start,
                NewsletterLog.period_end == period_end,
            )
            .first()
        )
        now_utc = datetime.now(timezone.utc)
        if existing:
            existing.sent_at = now_utc
            existing.delivery_status = delivery_status
            existing.error_message = error_message
            existing.is_recovered_run = existing.is_recovered_run or is_recovered_run
            existing.articles_selected = articles_selected
            existing.articles_excluded = articles_excluded
            log_obj = existing
        else:
            log_obj = NewsletterLog(
                subscriber_id=subscriber_id,
                frequency=frequency,
                period_start=period_start,
                period_end=period_end,
                sent_at=now_utc,
                delivery_status=delivery_status,
                is_recovered_run=is_recovered_run,
                articles_selected=articles_selected,
                articles_excluded=articles_excluded,
                error_message=error_message,
            )
            db.add(log_obj)
        if auto_commit:
            db.commit()
        return log_obj

    def run_for_frequency(
        self,
        db: Session,
        frequency: str,
        now_utc: datetime | None = None,
        is_recovered_run: bool = False,
    ) -> NewsletterBatchReport:
        period_start, period_end = compute_delivery_period(
            frequency,
            now_utc=now_utc,
            tz_name=self.settings.timezone,
        )
        report = NewsletterBatchReport(
            frequency=frequency,
            period_start=period_start,
            period_end=period_end,
        )

        subscribers = (
            db.query(Subscriber)
            .join(
                SubscriberDeliverySetting,
                SubscriberDeliverySetting.subscriber_id == Subscriber.id,
            )
            .filter(
                Subscriber.is_verified.is_(True),
                Subscriber.is_active.is_(True),
                SubscriberDeliverySetting.delivery_frequency == frequency,
            )
            .all()
        )
        if not subscribers:
            return report

        with _track_active_generation():
            precomputed_pool = self.build_global_news_pool(
                db,
                since_utc=period_start,
                until_utc=period_end,
                now_utc=now_utc,
            )

            for subscriber in subscribers:
                report.subscribers_targeted += 1
                outcome = self.send_to_subscriber(
                    db,
                    subscriber,
                    frequency=frequency,
                    period_start=period_start,
                    period_end=period_end,
                    is_recovered_run=is_recovered_run,
                    now_utc=now_utc,
                    precomputed_pool=precomputed_pool,
                )
                if outcome == "smtp_accepted":
                    report.newsletters_sent += 1
                elif outcome == "skipped_empty":
                    report.newsletters_skipped_empty += 1
                elif outcome == "skipped_duplicate":
                    report.newsletters_skipped_duplicate += 1
                else:
                    report.newsletters_failed += 1

        logger.info(
            "Newsletter run (%s): targeted=%d sent=%d skipped_empty=%d skipped_dup=%d failed=%d",
            frequency,
            report.subscribers_targeted,
            report.newsletters_sent,
            report.newsletters_skipped_empty,
            report.newsletters_skipped_duplicate,
            report.newsletters_failed,
        )
        return report

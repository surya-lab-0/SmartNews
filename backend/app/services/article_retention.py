from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import threading
import time
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.article import Article, ArticleCategory
from app.models.logs import EmailDeliveryLog, ExtractionAttemptLog, NewsletterLog, NewsletterSelectionLog
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.services.newsletter_service import (
    compute_delivery_period,
    is_newsletter_generation_active,
)

logger = logging.getLogger(__name__)

_CLEANUP_LOCK = threading.Lock()
TERMINAL_DELIVERY_STATUSES = ("smtp_accepted", "skipped_empty")


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _next_window_end(frequency: str, window_start_utc: datetime, tz_name: str) -> datetime:
    tz = ZoneInfo(tz_name)
    start_local = window_start_utc.astimezone(tz)
    if frequency == "daily":
        return (start_local + timedelta(days=1)).astimezone(timezone.utc)
    if frequency == "weekly":
        return (start_local + timedelta(days=7)).astimezone(timezone.utc)
    if frequency == "monthly":
        next_month = (start_local.replace(day=28) + timedelta(days=4)).replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        return next_month.astimezone(timezone.utc)
    raise ValueError(f"Unsupported frequency: {frequency}")


@dataclass
class ArticleCleanupReport:
    ran_at: datetime
    dry_run: bool
    retention_hours: int
    cutoff_utc: datetime
    total_articles_inspected: int = 0
    retained_younger_than_retention: int = 0
    retained_undated: int = 0
    protected_by_daily_newsletter: int = 0
    protected_by_weekly_newsletter: int = 0
    protected_by_monthly_newsletter: int = 0
    protected_by_pending_or_failed_deliveries: int = 0
    protected_by_active_generation: int = 0
    eligible_for_deletion: int = 0
    articles_deleted: int = 0
    duration_ms: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class _ProtectionContext:
    subs_by_freq: dict[str, set[int]]
    sub_categories: dict[int, set[int]]
    windows_by_freq: dict[str, list[tuple[datetime, datetime, set[int]]]]
    failed_windows: list[tuple[int, datetime, datetime, set[int]]]
    grace_hours: float
    allow_major_update_repeat: bool


class ArticleRetentionService:
    """Safely retains recent/needed articles and cleans expired unreferenced articles in batches.

    Preserves all collection, RSS, extraction, selection, and email delivery logs.
    """

    def _build_protection_context(
        self,
        db: Session,
        ref_now: datetime,
    ) -> _ProtectionContext:
        settings = get_settings()
        tz_name = settings.timezone
        grace_hours = float(max(0, settings.late_arrival_grace_hours))

        # Load active verified subscribers grouped by frequency (single lightweight query)
        sub_rows = (
            db.query(Subscriber.id, SubscriberDeliverySetting.delivery_frequency)
            .join(
                SubscriberDeliverySetting,
                SubscriberDeliverySetting.subscriber_id == Subscriber.id,
            )
            .filter(
                Subscriber.is_verified.is_(True),
                Subscriber.is_active.is_(True),
            )
            .all()
        )
        subs_by_freq: dict[str, set[int]] = {"daily": set(), "weekly": set(), "monthly": set()}
        active_sub_ids: list[int] = []
        for sub_id, freq in sub_rows:
            if freq in subs_by_freq:
                subs_by_freq[freq].add(sub_id)
                active_sub_ids.append(sub_id)

        sub_categories: dict[int, set[int]] = {sub_id: set() for sub_id in active_sub_ids}
        if active_sub_ids:
            for sub_id, cat_id in (
                db.query(SubscriberPreference.subscriber_id, SubscriberPreference.category_id)
                .filter(SubscriberPreference.subscriber_id.in_(active_sub_ids))
                .all()
            ):
                sub_categories.setdefault(sub_id, set()).add(cat_id)

        # Load NewsletterLogs for active subscribers to determine completed vs failed/pending windows
        completed_map: dict[tuple[str, datetime, datetime], set[int]] = {}
        failed_windows: list[tuple[int, datetime, datetime, set[int]]] = []
        active_sub_set = set(active_sub_ids)

        if active_sub_ids:
            nl_rows = (
                db.query(
                    NewsletterLog.subscriber_id,
                    NewsletterLog.frequency,
                    NewsletterLog.period_start,
                    NewsletterLog.period_end,
                    NewsletterLog.delivery_status,
                )
                .filter(NewsletterLog.subscriber_id.in_(active_sub_ids))
                .all()
            )
            for sub_id, freq, p_start, p_end, status in nl_rows:
                w_start = _as_utc(p_start)
                w_end = _as_utc(p_end)
                if status in TERMINAL_DELIVERY_STATUSES:
                    completed_map.setdefault((freq, w_start, w_end), set()).add(sub_id)
                else:
                    failed_windows.append(
                        (sub_id, w_start, w_end, sub_categories.get(sub_id, set()))
                    )

        windows_by_freq: dict[str, list[tuple[datetime, datetime, set[int]]]] = {
            "daily": [],
            "weekly": [],
            "monthly": [],
        }
        lookback = max(1, settings.missed_run_max_lookback_periods)

        for freq in ("daily", "weekly", "monthly"):
            freq_subs = subs_by_freq[freq]
            if not freq_subs:
                continue

            seen_windows: set[tuple[datetime, datetime]] = set()
            candidate_windows: list[tuple[datetime, datetime]] = []

            # 1. Closed scheduled windows eligible for missed-run recovery
            probe_utc = ref_now
            max_checks = lookback if freq == "daily" else 1
            for _step in range(max_checks):
                p_start, p_end = compute_delivery_period(
                    freq,
                    now_utc=probe_utc,
                    tz_name=tz_name,
                )
                if (p_start, p_end) in seen_windows:
                    break
                seen_windows.add((p_start, p_end))
                candidate_windows.append((p_start, p_end))
                probe_utc = p_start

            # 2. Currently open/upcoming accumulating windows up to ref_now
            latest_start, latest_end = compute_delivery_period(
                freq,
                now_utc=ref_now,
                tz_name=tz_name,
            )
            w_cursor = latest_end
            while w_cursor <= ref_now:
                w_next = _next_window_end(freq, w_cursor, tz_name)
                if (w_cursor, w_next) not in seen_windows:
                    seen_windows.add((w_cursor, w_next))
                    candidate_windows.append((w_cursor, w_next))
                if w_next <= w_cursor:
                    break
                w_cursor = w_next

            for w_start, w_end in candidate_windows:
                done_subs = completed_map.get((freq, w_start, w_end), set())
                pending_subs = freq_subs - done_subs
                if pending_subs:
                    windows_by_freq[freq].append((w_start, w_end, pending_subs))

        return _ProtectionContext(
            subs_by_freq=subs_by_freq,
            sub_categories=sub_categories,
            windows_by_freq=windows_by_freq,
            failed_windows=failed_windows,
            grace_hours=grace_hours,
            allow_major_update_repeat=(
                settings.cross_frequency_repeat_policy == "allow_major_update"
            ),
        )

    @staticmethod
    def _matches_window(
        published_utc: datetime,
        discovered_utc: datetime,
        w_start: datetime,
        w_end: datetime,
        grace_hours: float,
    ) -> bool:
        if w_start <= published_utc < w_end:
            return True
        if grace_hours > 0:
            grace_start = w_start - timedelta(hours=grace_hours)
            if grace_start <= published_utc < w_start and w_start <= discovered_utc < w_end:
                return True
        return False

    def _classify_expired_article(
        self,
        *,
        article_id: int,
        published_utc: datetime,
        discovered_utc: datetime,
        story_update_count: int,
        updated_at_source: datetime | None,
        art_category_ids: set[int],
        ctx: _ProtectionContext,
        failed_email_article_ids: set[int],
        delivered_by_article: dict[int, dict[int, datetime]],
    ) -> str:
        """Return protection reason ('pending_or_failed', 'daily', 'weekly', 'monthly') or 'eligible'."""
        if article_id in failed_email_article_ids:
            return "pending_or_failed"

        def _subscriber_already_received(sub_id: int) -> bool:
            sent_at = delivered_by_article.get(article_id, {}).get(sub_id)
            if sent_at is None:
                return False
            if (
                ctx.allow_major_update_repeat
                and story_update_count > 0
                and updated_at_source is not None
                and _as_utc(updated_at_source) > sent_at
            ):
                return False
            return True

        # Check explicit failed/pending NewsletterLog periods awaiting retry
        for sub_id, w_start, w_end, sub_cats in ctx.failed_windows:
            if not sub_cats or not (art_category_ids & sub_cats):
                continue
            if self._matches_window(published_utc, discovered_utc, w_start, w_end, ctx.grace_hours):
                return "pending_or_failed"

        # Check uncompleted or upcoming windows per frequency
        for freq in ("daily", "weekly", "monthly"):
            for w_start, w_end, pending_subs in ctx.windows_by_freq.get(freq, ()):
                if not self._matches_window(
                    published_utc, discovered_utc, w_start, w_end, ctx.grace_hours
                ):
                    continue
                for sub_id in pending_subs:
                    sub_cats = ctx.sub_categories.get(sub_id, set())
                    if not sub_cats or not (art_category_ids & sub_cats):
                        continue
                    if not _subscriber_already_received(sub_id):
                        return freq

        return "eligible"

    def run_cleanup(
        self,
        db: Session,
        *,
        now_utc: datetime | None = None,
        retention_hours: int | None = None,
        dry_run: bool | None = None,
        batch_size: int | None = None,
    ) -> ArticleCleanupReport:
        settings = get_settings()
        started_monotonic = time.monotonic()
        ref_now = _as_utc(now_utc or datetime.now(timezone.utc))
        eff_hours = retention_hours if retention_hours is not None else settings.article_retention_hours
        eff_dry_run = dry_run if dry_run is not None else settings.article_cleanup_dry_run
        eff_batch = max(1, batch_size if batch_size is not None else settings.article_cleanup_batch_size)
        cutoff_utc = ref_now - timedelta(hours=max(1, eff_hours))

        report = ArticleCleanupReport(
            ran_at=ref_now,
            dry_run=eff_dry_run,
            retention_hours=eff_hours,
            cutoff_utc=cutoff_utc,
        )

        if not _CLEANUP_LOCK.acquire(blocking=False):
            report.errors.append("Skipped cleanup: another cleanup execution is already running.")
            report.duration_ms = int((time.monotonic() - started_monotonic) * 1000)
            logger.warning(report.errors[-1])
            return report

        try:
            report.total_articles_inspected = db.query(func.count(Article.id)).scalar() or 0
            report.retained_younger_than_retention = (
                db.query(func.count(Article.id))
                .filter(Article.published_at.is_not(None), Article.published_at >= cutoff_utc)
                .scalar()
                or 0
            )
            report.retained_undated = (
                db.query(func.count(Article.id))
                .filter(Article.published_at.is_(None))
                .scalar()
                or 0
            )

            # Active newsletter generation check: never delete while newsletter generation is running
            if is_newsletter_generation_active():
                expired_count = (
                    db.query(func.count(Article.id))
                    .filter(Article.published_at.is_not(None), Article.published_at < cutoff_utc)
                    .scalar()
                    or 0
                )
                report.protected_by_active_generation = expired_count
                report.duration_ms = int((time.monotonic() - started_monotonic) * 1000)
                logger.info(
                    "Article cleanup deferred because newsletter generation is active (%d expired articles protected).",
                    expired_count,
                )
                return report

            ctx = self._build_protection_context(db, ref_now)
            eligible_ids: list[int] = []
            chunk_size = max(eff_batch, 250)
            last_id = 0

            # Stream only articles older than retention cutoff using ID keyset pagination
            while True:
                chunk_rows = (
                    db.query(
                        Article.id,
                        Article.published_at,
                        Article.discovered_at,
                        Article.fetched_at,
                        Article.story_update_count,
                        Article.updated_at_source,
                    )
                    .filter(
                        Article.published_at.is_not(None),
                        Article.published_at < cutoff_utc,
                        Article.id > last_id,
                    )
                    .order_by(Article.id.asc())
                    .limit(chunk_size)
                    .all()
                )
                if not chunk_rows:
                    break

                chunk_ids = [row[0] for row in chunk_rows]
                last_id = chunk_ids[-1]

                # Bulk-load categories and delivery records for just this chunk (zero N+1)
                cat_map: dict[int, set[int]] = {aid: set() for aid in chunk_ids}
                for aid, cid in (
                    db.query(ArticleCategory.article_id, ArticleCategory.category_id)
                    .filter(ArticleCategory.article_id.in_(chunk_ids))
                    .all()
                ):
                    cat_map.setdefault(aid, set()).add(cid)

                failed_email_article_ids: set[int] = set()
                delivered_by_article: dict[int, dict[int, datetime]] = {}
                for sub_id, aid, sent_at, status in (
                    db.query(
                        EmailDeliveryLog.subscriber_id,
                        EmailDeliveryLog.article_id,
                        EmailDeliveryLog.sent_at,
                        EmailDeliveryLog.delivery_status,
                    )
                    .filter(EmailDeliveryLog.article_id.in_(chunk_ids))
                    .all()
                ):
                    if aid is None:
                        continue
                    if status in TERMINAL_DELIVERY_STATUSES:
                        if status == "smtp_accepted":
                            delivered_by_article.setdefault(aid, {})[sub_id] = _as_utc(sent_at)
                    else:
                        failed_email_article_ids.add(aid)

                for aid, pub_at, disc_at, fetch_at, upd_cnt, upd_src in chunk_rows:
                    outcome = self._classify_expired_article(
                        article_id=aid,
                        published_utc=_as_utc(pub_at),
                        discovered_utc=_as_utc(disc_at or fetch_at or pub_at),
                        story_update_count=int(upd_cnt or 0),
                        updated_at_source=upd_src,
                        art_category_ids=cat_map.get(aid, set()),
                        ctx=ctx,
                        failed_email_article_ids=failed_email_article_ids,
                        delivered_by_article=delivered_by_article,
                    )
                    if outcome == "pending_or_failed":
                        report.protected_by_pending_or_failed_deliveries += 1
                    elif outcome == "daily":
                        report.protected_by_daily_newsletter += 1
                    elif outcome == "weekly":
                        report.protected_by_weekly_newsletter += 1
                    elif outcome == "monthly":
                        report.protected_by_monthly_newsletter += 1
                    else:
                        report.eligible_for_deletion += 1
                        eligible_ids.append(aid)

            # Safe batched deletion preserving all log tables
            if not eff_dry_run and eligible_ids:
                for start_idx in range(0, len(eligible_ids), eff_batch):
                    batch_ids = eligible_ids[start_idx : start_idx + eff_batch]
                    try:
                        # Explicitly preserve log history before removing expired articles
                        (
                            db.query(ExtractionAttemptLog)
                            .filter(ExtractionAttemptLog.article_id.in_(batch_ids))
                            .update({ExtractionAttemptLog.article_id: None}, synchronize_session=False)
                        )
                        (
                            db.query(NewsletterSelectionLog)
                            .filter(NewsletterSelectionLog.article_id.in_(batch_ids))
                            .update({NewsletterSelectionLog.article_id: None}, synchronize_session=False)
                        )
                        (
                            db.query(EmailDeliveryLog)
                            .filter(EmailDeliveryLog.article_id.in_(batch_ids))
                            .update({EmailDeliveryLog.article_id: None}, synchronize_session=False)
                        )
                        (
                            db.query(Article)
                            .filter(Article.duplicate_of_id.in_(batch_ids))
                            .update({Article.duplicate_of_id: None}, synchronize_session=False)
                        )
                        (
                            db.query(ArticleCategory)
                            .filter(ArticleCategory.article_id.in_(batch_ids))
                            .delete(synchronize_session=False)
                        )
                        deleted_count = (
                            db.query(Article)
                            .filter(Article.id.in_(batch_ids))
                            .delete(synchronize_session=False)
                        )
                        db.commit()
                        db.expire_all()
                        report.articles_deleted += int(deleted_count or 0)
                    except Exception as exc:
                        db.rollback()
                        msg = f"Batch article deletion failed for batch starting at {start_idx}: {exc}"
                        logger.exception(msg)
                        report.errors.append(msg)
                        break

        except Exception as exc:
            db.rollback()
            msg = f"Article retention cleanup failed: {exc}"
            logger.exception(msg)
            report.errors.append(msg)
        finally:
            _CLEANUP_LOCK.release()

        report.duration_ms = int((time.monotonic() - started_monotonic) * 1000)
        logger.info(
            "Article retention cleanup (%s, window=%dh): inspected=%d within_window=%d undated=%d "
            "protected(daily=%d, weekly=%d, monthly=%d, pending_or_failed=%d, active_gen=%d) "
            "eligible=%d deleted=%d duration=%dms errors=%d",
            "DRY-RUN" if report.dry_run else "EXECUTE",
            report.retention_hours,
            report.total_articles_inspected,
            report.retained_younger_than_retention,
            report.retained_undated,
            report.protected_by_daily_newsletter,
            report.protected_by_weekly_newsletter,
            report.protected_by_monthly_newsletter,
            report.protected_by_pending_or_failed_deliveries,
            report.protected_by_active_generation,
            report.eligible_for_deletion,
            report.articles_deleted,
            report.duration_ms,
            len(report.errors),
        )
        return report

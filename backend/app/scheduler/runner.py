from datetime import datetime, timedelta, timezone
import logging
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import SessionLocal
from app.jobs.collect_news import run_collection_job
from app.jobs.send_newsletter import run_newsletter_job
from app.models.logs import CollectionLog, NewsletterLog
from app.models.subscriber import Subscriber, SubscriberDeliverySetting
from app.services.article_retention import ArticleCleanupReport, ArticleRetentionService
from app.services.newsletter_service import NewsletterService, compute_delivery_period

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_article_cleanup_job() -> ArticleCleanupReport | None:
    """Execute scheduled two-day article retention cleanup respecting DRY_RUN & enabled flags."""
    settings = get_settings()
    if not settings.article_cleanup_enabled:
        logger.info("Article retention cleanup skipped (ARTICLE_CLEANUP_ENABLED=false).")
        return None
    db = SessionLocal()
    try:
        return ArticleRetentionService().run_cleanup(db)
    finally:
        db.close()


def _register_jobs(scheduler, settings, tz: ZoneInfo) -> None:
    interval_minutes = max(1, settings.news_collection_interval_minutes)

    scheduler.add_job(
        run_collection_job,
        trigger=CronTrigger(
            hour=settings.collection_hour,
            minute=settings.collection_minute,
            timezone=tz,
        ),
        id="daily_news_collection",
        name=f"Daily Auvyrix RSS & Scraper Collection ({settings.collection_hour:02d}:{settings.collection_minute:02d} IST)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=43200,
    )

    scheduler.add_job(
        run_collection_job,
        kwargs={"enrich_via_scraper": True},
        trigger=IntervalTrigger(
            minutes=interval_minutes,
            timezone=tz,
        ),
        id="periodic_news_refresh",
        name=f"Continuous RSS News Monitor (Every {interval_minutes}m)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=600,
    )

    scheduler.add_job(
        run_newsletter_job,
        kwargs={"frequency": "daily"},
        trigger=CronTrigger(
            hour=settings.daily_newsletter_hour,
            minute=settings.daily_newsletter_minute,
            timezone=tz,
        ),
        id="daily_newsletter_dispatch",
        name=f"Daily Newsletter Dispatch ({settings.daily_newsletter_hour:02d}:{settings.daily_newsletter_minute:02d} IST)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=43200,
    )

    scheduler.add_job(
        run_newsletter_job,
        kwargs={"frequency": "weekly"},
        trigger=CronTrigger(
            day_of_week=settings.weekly_newsletter_day,
            hour=settings.weekly_newsletter_hour,
            minute=settings.weekly_newsletter_minute,
            timezone=tz,
        ),
        id="weekly_newsletter_dispatch",
        name=f"Weekly Newsletter Dispatch ({settings.weekly_newsletter_day.title()} {settings.weekly_newsletter_hour:02d}:{settings.weekly_newsletter_minute:02d} IST)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=86400,
    )

    scheduler.add_job(
        run_newsletter_job,
        kwargs={"frequency": "monthly"},
        trigger=CronTrigger(
            day=settings.monthly_newsletter_day,
            hour=settings.monthly_newsletter_hour,
            minute=settings.monthly_newsletter_minute,
            timezone=tz,
        ),
        id="monthly_newsletter_dispatch",
        name=f"Monthly Newsletter Dispatch (Day {settings.monthly_newsletter_day} {settings.monthly_newsletter_hour:02d}:{settings.monthly_newsletter_minute:02d} IST)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=172800,
    )

    scheduler.add_job(
        run_article_cleanup_job,
        trigger=CronTrigger(
            hour=settings.article_cleanup_hour,
            minute=settings.article_cleanup_minute,
            timezone=tz,
        ),
        id="daily_article_retention_cleanup",
        name=f"Daily Two-Day Article Retention Cleanup ({settings.article_cleanup_hour:02d}:{settings.article_cleanup_minute:02d} IST)",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=43200,
    )


def build_scheduler() -> BlockingScheduler:
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    scheduler = BlockingScheduler(timezone=tz)
    _register_jobs(scheduler, settings, tz)
    return scheduler


def build_background_scheduler() -> BackgroundScheduler:
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    scheduler = BackgroundScheduler(timezone=tz)
    _register_jobs(scheduler, settings, tz)
    return scheduler


def recover_missed_newsletter_runs(
    db: Session | None = None,
    *,
    now_utc: datetime | None = None,
    newsletter_service: NewsletterService | None = None,
) -> list[dict]:
    """Detect and safely recover missed daily, weekly, and monthly newsletter periods."""
    settings = get_settings()
    if not settings.missed_run_recovery_enabled:
        return []

    owns_session = db is None
    session = db or SessionLocal()
    service = newsletter_service or NewsletterService()
    ref_now = now_utc or datetime.now(timezone.utc)
    lookback = max(1, settings.missed_run_max_lookback_periods)
    recovered_reports: list[dict] = []

    try:
        for frequency in ("daily", "weekly", "monthly"):
            active_subs = (
                session.query(Subscriber.id)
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
            sub_ids = [row[0] for row in active_subs]
            if not sub_ids:
                continue

            # Walk backwards from most recent closed scheduled period up to lookback periods
            probe_utc = ref_now
            seen_periods: set[tuple[datetime, datetime]] = set()
            max_checks = lookback if frequency == "daily" else 1
            for _step in range(max_checks):
                period_start, period_end = compute_delivery_period(
                    frequency,
                    now_utc=probe_utc,
                    tz_name=settings.timezone,
                )
                if (period_start, period_end) in seen_periods:
                    break
                seen_periods.add((period_start, period_end))

                if period_end > ref_now:
                    probe_utc = period_start
                    continue

                completed_count = (
                    session.query(NewsletterLog.subscriber_id)
                    .filter(
                        NewsletterLog.subscriber_id.in_(sub_ids),
                        NewsletterLog.frequency == frequency,
                        NewsletterLog.period_start == period_start,
                        NewsletterLog.period_end == period_end,
                        NewsletterLog.delivery_status.in_(("smtp_accepted", "skipped_empty")),
                    )
                    .distinct()
                    .count()
                )
                if completed_count < len(sub_ids):
                    report = service.run_for_frequency(
                        session,
                        frequency,
                        now_utc=period_end,
                        is_recovered_run=True,
                    )
                    recovered_reports.append(
                        {
                            "frequency": frequency,
                            "period_start": period_start.isoformat(),
                            "period_end": period_end.isoformat(),
                            "sent": report.newsletters_sent,
                            "skipped_empty": report.newsletters_skipped_empty,
                            "skipped_duplicate": report.newsletters_skipped_duplicate,
                            "failed": report.newsletters_failed,
                        }
                    )
                    logger.info(
                        "Recovered missed %s newsletter period [%s, %s): sent=%d skipped_empty=%d",
                        frequency,
                        period_start.isoformat(),
                        period_end.isoformat(),
                        report.newsletters_sent,
                        report.newsletters_skipped_empty,
                    )

                probe_utc = period_start
        return recovered_reports
    finally:
        if owns_session:
            session.close()


def run_startup_catchup_if_stale() -> None:
    """Run an immediate collection if cache is stale and recover missed newsletter periods."""
    settings = get_settings()
    db = SessionLocal()
    try:
        latest = (
            db.query(CollectionLog)
            .filter(CollectionLog.collection_status.in_(["success", "partial_success"]))
            .order_by(CollectionLog.started_at.desc())
            .first()
        )
        now = datetime.now(timezone.utc)
        stale_cutoff = now - timedelta(minutes=max(1, settings.news_collection_interval_minutes))
        if not latest:
            should_run = True
        else:
            started = latest.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            should_run = started < stale_cutoff
    finally:
        db.close()

    if should_run:
        logger.info("Latest news cache is older than %dm; running catch-up collection on startup...", settings.news_collection_interval_minutes)
        run_collection_job(enrich_via_scraper=True)

    recover_missed_newsletter_runs()
    if settings.article_cleanup_enabled:
        run_article_cleanup_job()


if __name__ == "__main__":
    run_startup_catchup_if_stale()
    sched = build_scheduler()
    logger.info("Starting Auvyrix standalone APScheduler process...")
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Auvyrix scheduler stopped.")

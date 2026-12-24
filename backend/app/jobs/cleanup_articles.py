"""Standalone CLI entrypoint to run seven-day article retention cleanup."""

import argparse
import logging

from app.config import get_settings
from app.database.session import SessionLocal
from app.services.article_retention import ArticleRetentionService

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Run Auvyrix article retention cleanup."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate cleanup without deleting rows (default when ARTICLE_CLEANUP_DRY_RUN=true).",
    )
    mode_group.add_argument(
        "--execute",
        action="store_true",
        help="Perform real deletion of eligible expired articles.",
    )
    parser.add_argument(
        "--retention-hours",
        type=int,
        default=settings.article_retention_hours,
        help="Retention age window in hours (default: 168).",
    )
    args = parser.parse_args()

    dry_run = True if args.dry_run else (False if args.execute else settings.article_cleanup_dry_run)

    db = SessionLocal()
    try:
        report = ArticleRetentionService().run_cleanup(
            db,
            retention_hours=args.retention_hours,
            dry_run=dry_run,
        )
        print(
            f"Cleanup finished (dry_run={report.dry_run}): "
            f"inspected={report.total_articles_inspected}, "
            f"retained_<{report.retention_hours}h={report.retained_younger_than_retention}, "
            f"protected(daily={report.protected_by_daily_newsletter}, "
            f"weekly={report.protected_by_weekly_newsletter}, "
            f"monthly={report.protected_by_monthly_newsletter}, "
            f"pending_failed={report.protected_by_pending_or_failed_deliveries}), "
            f"eligible={report.eligible_for_deletion}, "
            f"deleted={report.articles_deleted}, "
            f"duration_ms={report.duration_ms}, "
            f"errors={len(report.errors)}"
        )
        return 1 if report.errors else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

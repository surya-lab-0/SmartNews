import argparse
import logging
import sys

from app.database.session import SessionLocal
from app.services.newsletter_service import NewsletterService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_newsletter_job(frequency: str) -> int:
    db = SessionLocal()
    try:
        service = NewsletterService()
        report = service.run_for_frequency(db, frequency=frequency)
        logger.info(
            "Newsletter job finished (%s): targeted=%d sent=%d skipped_empty=%d skipped_duplicate=%d failed=%d",
            frequency,
            report.subscribers_targeted,
            report.newsletters_sent,
            report.newsletters_skipped_empty,
            report.newsletters_skipped_duplicate,
            report.newsletters_failed,
        )
        return 0 if report.newsletters_failed == 0 else 1
    except Exception:
        logger.exception("Standalone newsletter job failed for frequency=%s", frequency)
        return 1
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SmartNews newsletter distribution.")
    parser.add_argument(
        "--frequency",
        required=True,
        choices=["daily", "weekly", "monthly"],
        help="Delivery cadence to process.",
    )
    args = parser.parse_args()
    return run_newsletter_job(args.frequency)


if __name__ == "__main__":
    sys.exit(main())

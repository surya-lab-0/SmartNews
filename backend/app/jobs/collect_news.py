import logging
import sys

from app.database.session import SessionLocal
from app.services.news_pipeline import NewsCollectionPipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_collection_job(enrich_via_scraper: bool = True) -> int:
    db = SessionLocal()
    try:
        pipeline = NewsCollectionPipeline()
        result = pipeline.run(db, enrich_via_scraper=enrich_via_scraper)
        logger.info(
            "Collection finished: status=%s feeds=%d/%d found=%d inserted=%d updated=%d failures=%d",
            result.status,
            result.feeds_succeeded,
            result.feeds_checked,
            result.articles_found,
            result.articles_inserted,
            result.articles_updated,
            result.extraction_failures,
        )
        return 0 if result.status in ("success", "partial_success") else 1
    except Exception:
        logger.exception("Standalone news collection job failed")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(run_collection_job())

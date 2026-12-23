import hmac
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.scheduler.runner import recover_missed_newsletter_runs
from app.services.news_pipeline import NewsCollectionPipeline
from app.services.newsletter_service import NewsletterService

router = APIRouter(prefix="/cron", tags=["Scheduler Cron"])


class CronRunRequest(BaseModel):
    action: Literal["collect", "daily", "weekly", "monthly", "recover"] = "collect"


def _verify_cron_secret(x_cron_secret: str | None = Header(default=None)) -> None:
    configured = get_settings().cron_secret
    if not configured or len(configured) < 24:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="External cron trigger is disabled (CRON_SECRET not configured).",
        )
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid cron secret.",
        )


@router.post("/run")
def execute_scheduled_cron(
    payload: CronRunRequest,
    _auth: None = Depends(_verify_cron_secret),
    db: Session = Depends(get_db),
):
    """Protected endpoint for external cloud cron services (e.g., Render Cron / GitHub Actions)."""
    if payload.action == "collect":
        res = NewsCollectionPipeline().run(db, enrich_via_scraper=True)
        return {
            "action": "collect",
            "status": res.status,
            "articles_found": res.articles_found,
            "articles_inserted": res.articles_inserted,
            "articles_updated": res.articles_updated,
        }

    if payload.action in ("daily", "weekly", "monthly"):
        rep = NewsletterService().run_for_frequency(db, frequency=payload.action)
        return {
            "action": payload.action,
            "period_start": rep.period_start.isoformat(),
            "period_end": rep.period_end.isoformat(),
            "subscribers_targeted": rep.subscribers_targeted,
            "newsletters_sent": rep.newsletters_sent,
            "newsletters_skipped_empty": rep.newsletters_skipped_empty,
            "newsletters_skipped_duplicate": rep.newsletters_skipped_duplicate,
            "newsletters_failed": rep.newsletters_failed,
        }

    recovered = recover_missed_newsletter_runs(db=db)
    return {
        "action": "recover",
        "recovered_runs": recovered,
    }

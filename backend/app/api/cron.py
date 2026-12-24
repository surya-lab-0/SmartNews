import hmac
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db

router = APIRouter(prefix="/cron", tags=["Scheduler Cron"])

CronAction = Literal["collect", "daily", "weekly", "monthly", "recover", "daily_all"]


class CronRunRequest(BaseModel):
    action: CronAction = "collect"


def _verify_cron_secret(
    x_cron_secret: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    configured = (get_settings().cron_secret or "").strip()
    if not configured or len(configured) < 24:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="External cron trigger is disabled (CRON_SECRET not configured).",
        )

    presented = (x_cron_secret or "").strip()
    if not presented and authorization and authorization.lower().startswith("bearer "):
        presented = authorization[7:].strip()

    if not presented or not hmac.compare_digest(presented, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid cron secret.",
        )


def _execute_cron_action(action: CronAction, db: Session) -> dict:
    if action == "collect":
        from app.services.news_pipeline import NewsCollectionPipeline

        res = NewsCollectionPipeline(max_scrapes_per_run=10).run(
            db, enrich_via_scraper=True
        )
        return {
            "action": "collect",
            "status": res.status,
            "articles_found": res.articles_found,
            "articles_inserted": res.articles_inserted,
            "articles_updated": res.articles_updated,
        }

    if action == "daily_all":
        from app.scheduler.runner import recover_missed_newsletter_runs
        from app.services.news_pipeline import NewsCollectionPipeline
        from app.services.newsletter_service import NewsletterService

        col = NewsCollectionPipeline(max_scrapes_per_run=10).run(
            db, enrich_via_scraper=True
        )
        rep = NewsletterService().run_for_frequency(db, frequency="daily")
        recovered = recover_missed_newsletter_runs(db=db)
        return {
            "action": "daily_all",
            "collection_status": col.status,
            "articles_inserted": col.articles_inserted,
            "daily_sent": rep.newsletters_sent,
            "daily_failed": rep.newsletters_failed,
            "recovered_runs": recovered,
        }

    if action in ("daily", "weekly", "monthly"):
        from app.services.newsletter_service import NewsletterService

        rep = NewsletterService().run_for_frequency(db, frequency=action)
        return {
            "action": action,
            "period_start": rep.period_start.isoformat(),
            "period_end": rep.period_end.isoformat(),
            "subscribers_targeted": rep.subscribers_targeted,
            "newsletters_sent": rep.newsletters_sent,
            "newsletters_skipped_empty": rep.newsletters_skipped_empty,
            "newsletters_skipped_duplicate": rep.newsletters_skipped_duplicate,
            "newsletters_failed": rep.newsletters_failed,
        }

    from app.scheduler.runner import recover_missed_newsletter_runs

    recovered = recover_missed_newsletter_runs(db=db)
    return {
        "action": "recover",
        "recovered_runs": recovered,
    }


@router.get("/run/{action}")
def execute_scheduled_cron_get_path(
    action: CronAction,
    _auth: None = Depends(_verify_cron_secret),
    db: Session = Depends(get_db),
):
    """Path-based GET endpoint for Vercel Schedules (Authorization: Bearer CRON_SECRET)."""
    return _execute_cron_action(action, db)


@router.post("/run/{action}")
def execute_scheduled_cron_post_path(
    action: CronAction,
    _auth: None = Depends(_verify_cron_secret),
    db: Session = Depends(get_db),
):
    """Path-based POST endpoint for Vercel Schedules / external cron services."""
    return _execute_cron_action(action, db)


@router.get("/run")
def execute_scheduled_cron_get(
    action: CronAction = Query(default="daily_all"),
    _auth: None = Depends(_verify_cron_secret),
    db: Session = Depends(get_db),
):
    """Protected GET endpoint for external cron / Vercel Schedules."""
    return _execute_cron_action(action, db)


@router.post("/run")
def execute_scheduled_cron(
    payload: CronRunRequest,
    _auth: None = Depends(_verify_cron_secret),
    db: Session = Depends(get_db),
):
    """Protected POST endpoint for external cloud cron services (e.g., cron-job.org / GitHub Actions)."""
    return _execute_cron_action(payload.action, db)

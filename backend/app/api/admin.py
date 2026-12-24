from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import (
    get_current_admin,
    get_current_admin_csrf,
    get_current_admin_session_csrf,
)
from app.auth.rate_limiter import enforce_rate_limit
from app.auth.security import verify_password
from app.config import get_settings
from app.database.seed import ensure_default_categories
from app.database.session import check_database_health, get_db
from app.models.article import Article, ArticleCategory, Category
from app.models.auth import AuthSession, EmailVerificationToken
from app.models.logs import (
    AdminAuditLog,
    CollectionLog,
    EmailDeliveryLog,
    ExtractionAttemptLog,
    FeedCollectionLog,
    NewsletterDispatchLock,
    NewsletterLog,
    NewsletterSelectionLog,
)
from app.models.subscriber import (
    Subscriber,
    SubscriberDeliverySetting,
    SubscriberPreference,
)
from app.schemas.admin import (
    AdminReauthRequest,
    AdminReauthResponse,
    AdminStatsResponse,
    ArticleInspectionResponse,
    CategoryArticleStat,
    CollectionLogResponse,
    DbClearRequest,
    DbClearResponse,
    DbOverviewResponse,
    DbTableRowsResponse,
    DbTableSummary,
    EmailLogResponse,
    ExclusionReasonStat,
    FeedCollectionLogResponse,
    FrequencyMonitoringStat,
    ImportanceLevelStat,
    ManualCollectionResponse,
    NewsletterDispatchRequest,
    NewsletterDispatchResponse,
    NewsletterLogResponse,
    NewsletterRecipientPreviewResponse,
    NewsletterSelectionLogResponse,
    PipelineCollectorVerification,
    PipelineNewsletterVerification,
    PipelineVerificationResponse,
    SmtpStatusResponse,
    SubscriberSummaryResponse,
    TestNewsletterRequest,
    VerificationArticleLink,
    VerificationNewsletterSection,
)
from app.schemas.auth import MessageResponse

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(get_current_admin)],
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _write_audit_log(
    db: Session,
    *,
    admin: Subscriber,
    action: str,
    target: str | None = None,
    details: dict | None = None,
    status_val: str = "success",
    client_ip: str | None = None,
) -> None:
    db.add(
        AdminAuditLog(
            admin_id=admin.id,
            admin_email=admin.email,
            action=action[:64],
            target=target[:255] if target else None,
            details=json.dumps(details, default=str) if details is not None else None,
            status=status_val[:24],
            client_ip=client_ip[:64] if client_ip else None,
        )
    )
    db.commit()


def _verify_admin_password_or_raise(
    db: Session,
    *,
    admin: Subscriber,
    password: str,
    action: str,
    target: str | None,
    request: Request,
) -> None:
    ip = _client_ip(request)
    enforce_rate_limit("admin_reauth_ip", ip, max_requests=10, window_seconds=300, db=db)
    enforce_rate_limit("admin_reauth_user", str(admin.id), max_requests=10, window_seconds=300, db=db)
    if not password or not verify_password(password, admin.password_hash):
        _write_audit_log(
            db,
            admin=admin,
            action=action,
            target=target,
            details={"reason": "invalid_password"},
            status_val="denied",
            client_ip=ip,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator password verification failed.",
        )


@router.post("/collect", response_model=ManualCollectionResponse)
def trigger_manual_collection(
    _admin: Subscriber = Depends(get_current_admin_csrf),
    db: Session = Depends(get_db),
):
    pipeline_cls = globals().get("NewsCollectionPipeline") or __getattr__("NewsCollectionPipeline")
    result = pipeline_cls().run(db, enrich_via_scraper=True)
    return ManualCollectionResponse(
        collection_log_id=result.collection_log_id,
        status=result.status,
        feeds_checked=result.feeds_checked,
        feeds_succeeded=result.feeds_succeeded,
        feeds_failed=result.feeds_failed,
        articles_found=result.articles_found,
        articles_inserted=result.articles_inserted,
        articles_updated=result.articles_updated,
        extraction_failures=result.extraction_failures,
    )


@router.get("/collection-status", response_model=CollectionLogResponse | None)
def get_collection_status(
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    latest = (
        db.query(CollectionLog)
        .order_by(CollectionLog.started_at.desc())
        .first()
    )
    if not latest:
        return None
    return CollectionLogResponse(
        id=latest.id,
        started_at=latest.started_at,
        completed_at=latest.completed_at,
        feeds_checked=latest.feeds_checked,
        articles_found=latest.articles_found,
        articles_inserted=latest.articles_inserted,
        extraction_failures=latest.extraction_failures,
        collection_status=latest.collection_status,
        error_message=latest.error_message,
    )


@router.get("/collection-logs", response_model=list[CollectionLogResponse])
def get_collection_logs(
    limit: int = Query(default=20, ge=1, le=100),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(CollectionLog)
        .order_by(CollectionLog.started_at.desc())
        .limit(limit)
        .all()
    )
    return [
        CollectionLogResponse(
            id=item.id,
            started_at=item.started_at,
            completed_at=item.completed_at,
            feeds_checked=item.feeds_checked,
            articles_found=item.articles_found,
            articles_inserted=item.articles_inserted,
            extraction_failures=item.extraction_failures,
            collection_status=item.collection_status,
            error_message=item.error_message,
        )
        for item in logs
    ]


@router.get("/feed-logs", response_model=list[FeedCollectionLogResponse])
def get_feed_collection_logs(
    limit: int = Query(default=40, ge=1, le=200),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(FeedCollectionLog)
        .order_by(FeedCollectionLog.created_at.desc(), FeedCollectionLog.id.desc())
        .limit(limit)
        .all()
    )
    return [
        FeedCollectionLogResponse(
            id=item.id,
            collection_log_id=item.collection_log_id,
            feed_name=item.feed_name,
            feed_url=item.feed_url,
            primary_category=item.primary_category,
            status=item.status,
            articles_discovered=item.articles_discovered,
            retry_count=item.retry_count,
            http_status=item.http_status,
            error_message=item.error_message,
            duration_ms=item.duration_ms,
            created_at=item.created_at,
        )
        for item in logs
    ]


@router.get("/selection-logs", response_model=list[NewsletterSelectionLogResponse])
def get_selection_logs(
    limit: int = Query(default=50, ge=1, le=200),
    decision: str | None = Query(default=None),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(NewsletterSelectionLog)
    if decision in ("selected", "excluded"):
        query = query.filter(NewsletterSelectionLog.decision == decision)
    logs = (
        query.order_by(NewsletterSelectionLog.created_at.desc(), NewsletterSelectionLog.id.desc())
        .limit(limit)
        .all()
    )
    return [
        NewsletterSelectionLogResponse(
            id=item.id,
            newsletter_log_id=item.newsletter_log_id,
            subscriber_id=item.subscriber_id,
            article_id=item.article_id,
            decision=item.decision,
            reason=item.reason,
            importance_score=item.importance_score,
            importance_level=item.importance_level,
            quality_score=item.quality_score,
            created_at=item.created_at,
        )
        for item in logs
    ]


@router.get("/articles/inspect", response_model=list[ArticleInspectionResponse])
def inspect_articles_scoring(
    limit: int = Query(default=25, ge=1, le=100),
    importance_level: str | None = Query(default=None),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Article).options(
        joinedload(Article.categories).joinedload(ArticleCategory.category)
    )
    if importance_level:
        query = query.filter(Article.importance_level == importance_level.upper())

    articles = (
        query.order_by(Article.importance_score.desc(), Article.fetched_at.desc())
        .limit(limit)
        .all()
    )
    results: list[ArticleInspectionResponse] = []
    for art in articles:
        missing: list[str] = []
        if art.missing_fields_json:
            try:
                parsed = json.loads(art.missing_fields_json)
                if isinstance(parsed, list):
                    missing = [str(x) for x in parsed]
            except ValueError:
                missing = []
        results.append(
            ArticleInspectionResponse(
                id=art.id,
                title=art.title,
                source=art.source,
                url=art.url,
                categories=sorted(
                    {
                        link.category.category_name
                        for link in art.categories
                        if link.category is not None
                    }
                ),
                extraction_status=art.extraction_status,
                extraction_method=art.extraction_method,
                extraction_error=art.extraction_error,
                retry_count=art.retry_count,
                quality_score=art.quality_score,
                quality_status=art.quality_status,
                missing_fields=missing,
                importance_score=art.importance_score,
                importance_level=art.importance_level,
                impact_score=art.impact_score,
                novelty_score=art.novelty_score,
                source_credibility_score=art.source_credibility_score,
                relevance_score=art.relevance_score,
                timeliness_score=art.timeliness_score,
                coverage_score=art.coverage_score,
                coverage_count=art.coverage_count,
                importance_reason=art.importance_reason,
                is_duplicate=art.is_duplicate,
                duplicate_of_id=art.duplicate_of_id,
                duplicate_reason=art.duplicate_reason,
                is_qualified=art.is_qualified,
                qualification_reason=art.qualification_reason,
                published_at=art.published_at,
                updated_at_source=art.updated_at_source,
                discovered_at=art.discovered_at,
                extracted_at=art.extracted_at,
                last_checked_at=art.last_checked_at,
                is_date_known=art.is_date_known,
                next_retry_at=art.next_retry_at,
                is_permanently_blocked=art.is_permanently_blocked,
                story_update_count=art.story_update_count,
                fetched_at=art.fetched_at,
            )
        )
    return results


@router.get("/newsletter-logs", response_model=list[NewsletterLogResponse])
def get_admin_newsletter_logs(
    limit: int = Query(default=30, ge=1, le=100),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(NewsletterLog)
        .options(joinedload(NewsletterLog.subscriber))
        .order_by(NewsletterLog.sent_at.desc())
        .limit(limit)
        .all()
    )
    return [
        NewsletterLogResponse(
            id=item.id,
            subscriber_id=item.subscriber_id,
            subscriber_email=item.subscriber.email if item.subscriber else "",
            frequency=item.frequency,
            period_start=item.period_start,
            period_end=item.period_end,
            sent_at=item.sent_at,
            delivery_status=item.delivery_status,
            is_recovered_run=item.is_recovered_run,
            articles_selected=item.articles_selected,
            articles_excluded=item.articles_excluded,
            error_message=item.error_message,
        )
        for item in logs
    ]


@router.get("/email-logs", response_model=list[EmailLogResponse])
def get_admin_email_logs(
    limit: int = Query(default=30, ge=1, le=100),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(EmailDeliveryLog)
        .options(
            joinedload(EmailDeliveryLog.subscriber),
            joinedload(EmailDeliveryLog.article),
        )
        .order_by(EmailDeliveryLog.sent_at.desc())
        .limit(limit)
        .all()
    )
    return [
        EmailLogResponse(
            id=item.id,
            subscriber_id=item.subscriber_id,
            subscriber_email=item.subscriber.email if item.subscriber else "",
            article_id=item.article_id,
            article_title=item.article.title if item.article else "Archived Article (Cleaned Up)",
            sent_at=item.sent_at,
            delivery_status=item.delivery_status,
            error_message=item.error_message,
        )
        for item in logs
    ]


@router.get("/subscribers", response_model=list[SubscriberSummaryResponse])
def get_admin_subscribers(
    limit: int = Query(default=50, ge=1, le=200),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    subscribers = (
        db.query(Subscriber)
        .options(
            joinedload(Subscriber.delivery_setting),
            joinedload(Subscriber.preferences).joinedload(SubscriberPreference.category),
        )
        .order_by(Subscriber.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        SubscriberSummaryResponse(
            id=sub.id,
            full_name=sub.full_name,
            email=sub.email,
            is_verified=sub.is_verified,
            is_active=sub.is_active,
            is_admin=sub.is_admin,
            delivery_frequency=(
                sub.delivery_setting.delivery_frequency
                if sub.delivery_setting
                else "daily"
            ),
            categories=[
                pref.category.category_name
                for pref in sub.preferences
                if pref.category is not None
            ],
            created_at=sub.created_at,
        )
        for sub in subscribers
    ]


@router.post("/smtp/test", response_model=MessageResponse)
def send_smtp_test_email(
    admin: Subscriber = Depends(get_current_admin_csrf),
):
    from app.services.email_service import EmailService

    email_service = EmailService()
    if not email_service.is_configured():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SMTP is not configured on the backend. Set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD, and SMTP_FROM_EMAIL in backend/.env.",
        )
    result = email_service.send_email(
        to_email=admin.email,
        subject="Auvyrix SMTP Configuration Test",
        html_body="<p>Your Auvyrix SMTP configuration accepted this test message.</p>",
        text_body="Your Auvyrix SMTP configuration accepted this test message.",
    )
    if not result.accepted:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"SMTP connection failed: {result.error_message or result.status}",
        )
    return MessageResponse(
        message=f"SMTP accepted the test email for {admin.email}."
    )


@router.post("/newsletter/test", response_model=MessageResponse)
def send_test_newsletter(
    payload: TestNewsletterRequest,
    admin: Subscriber = Depends(get_current_admin_csrf),
    db: Session = Depends(get_db),
):
    target_subscriber = (
        db.get(Subscriber, payload.subscriber_id)
        if payload.subscriber_id is not None
        else admin
    )
    if not target_subscriber:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target subscriber not found.",
        )

    from app.services.newsletter_service import NewsletterService, compute_delivery_period

    settings = get_settings()
    period_start, period_end = compute_delivery_period(
        payload.frequency, tz_name=settings.timezone
    )
    outcome = NewsletterService().send_to_subscriber(
        db,
        target_subscriber,
        frequency=payload.frequency,
        period_start=period_start,
        period_end=period_end,
        force_period_bypass=True,
    )
    if outcome == "smtp_accepted":
        return MessageResponse(
            message=f"Test newsletter accepted by SMTP for {target_subscriber.email}."
        )
    if outcome == "skipped_empty":
        return MessageResponse(
            message="No eligible new articles matched the subscriber's categories."
        )
    if outcome == "skipped_ineligible":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target subscriber is unverified or inactive.",
        )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Newsletter test dispatch did not complete ({outcome}). Check SMTP configuration.",
    )


@router.post("/reauth", response_model=AdminReauthResponse)
def reauthenticate_admin_session(
    payload: AdminReauthRequest,
    request: Request,
    session_and_admin: tuple[AuthSession, Subscriber] = Depends(get_current_admin_session_csrf),
    db: Session = Depends(get_db),
):
    auth_session, admin = session_and_admin
    settings = get_settings()
    _verify_admin_password_or_raise(
        db,
        admin=admin,
        password=payload.admin_password,
        action="admin_reauth",
        target=f"session:{auth_session.id}",
        request=request,
    )
    now = datetime.now(timezone.utc)
    auth_session.admin_reauth_at = now
    db.commit()
    _write_audit_log(
        db,
        admin=admin,
        action="admin_reauth",
        target=f"session:{auth_session.id}",
        details={"ttl_seconds": settings.admin_reauth_ttl_seconds},
        status_val="success",
        client_ip=_client_ip(request),
    )
    return AdminReauthResponse(
        reauth_valid_seconds=settings.admin_reauth_ttl_seconds,
        expires_at=now + timedelta(seconds=settings.admin_reauth_ttl_seconds),
        message="Administrator password verified for row deletion (valid for 5 minutes).",
    )


@router.get("/newsletter/preview-recipients", response_model=NewsletterRecipientPreviewResponse)
def preview_newsletter_recipients(
    frequency: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    from app.services.newsletter_service import compute_delivery_period

    settings = get_settings()
    period_start, period_end = compute_delivery_period(
        frequency, tz_name=settings.timezone
    )
    recipient_count = (
        db.query(func.count(Subscriber.id))
        .join(
            SubscriberDeliverySetting,
            SubscriberDeliverySetting.subscriber_id == Subscriber.id,
        )
        .filter(
            Subscriber.is_verified.is_(True),
            Subscriber.is_active.is_(True),
            SubscriberDeliverySetting.delivery_frequency == frequency,
        )
        .scalar()
        or 0
    )
    active_total = (
        db.query(func.count(Subscriber.id))
        .filter(Subscriber.is_verified.is_(True), Subscriber.is_active.is_(True))
        .scalar()
        or 0
    )
    return NewsletterRecipientPreviewResponse(
        frequency=frequency,
        recipient_count=recipient_count,
        active_subscribers_total=active_total,
        period_start=period_start,
        period_end=period_end,
    )


@router.post("/newsletter/dispatch", response_model=NewsletterDispatchResponse)
def dispatch_newsletters_to_subscribers(
    payload: NewsletterDispatchRequest,
    request: Request,
    admin: Subscriber = Depends(get_current_admin_csrf),
    db: Session = Depends(get_db),
):
    """Send scheduled-style personalized newsletters to all eligible verified, active subscribers."""
    _verify_admin_password_or_raise(
        db,
        admin=admin,
        password=payload.admin_password,
        action="newsletter_dispatch",
        target=f"frequency:{payload.frequency}",
        request=request,
    )

    from app.services.newsletter_service import NewsletterService, compute_delivery_period

    settings = get_settings()
    period_start, period_end = compute_delivery_period(
        payload.frequency, tz_name=settings.timezone
    )
    dispatch_key = f"{payload.frequency}:{period_start.isoformat()}:{period_end.isoformat()}"
    now = datetime.now(timezone.utc)

    # Cross-instance serverless lock stored in PostgreSQL/SQLite
    db.query(NewsletterDispatchLock).filter(
        NewsletterDispatchLock.expires_at <= now
    ).delete(synchronize_session=False)
    db.commit()

    lock_row = NewsletterDispatchLock(
        dispatch_key=dispatch_key,
        frequency=payload.frequency,
        period_start=period_start,
        period_end=period_end,
        locked_by=admin.email,
        locked_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    db.add(lock_row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {payload.frequency} newsletter dispatch for this period is already in progress.",
        )

    try:
        report = NewsletterService().run_for_frequency(db, frequency=payload.frequency)
    finally:
        try:
            db.query(NewsletterDispatchLock).filter(
                NewsletterDispatchLock.dispatch_key == dispatch_key
            ).delete(synchronize_session=False)
            db.commit()
        except Exception:
            db.rollback()

    _write_audit_log(
        db,
        admin=admin,
        action="newsletter_dispatch",
        target=f"frequency:{payload.frequency}",
        details={
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "targeted": report.subscribers_targeted,
            "sent": report.newsletters_sent,
            "skipped_empty": report.newsletters_skipped_empty,
            "skipped_duplicate": report.newsletters_skipped_duplicate,
            "failed": report.newsletters_failed,
        },
        status_val="success",
        client_ip=_client_ip(request),
    )

    msg = (
        f"Processed {report.subscribers_targeted} verified {payload.frequency} subscriber(s): "
        f"{report.newsletters_sent} sent, "
        f"{report.newsletters_skipped_empty} skipped (no new articles), "
        f"{report.newsletters_skipped_duplicate} skipped (already sent this period), "
        f"{report.newsletters_failed} failed."
    )
    return NewsletterDispatchResponse(
        frequency=report.frequency,
        subscribers_targeted=report.subscribers_targeted,
        newsletters_sent=report.newsletters_sent,
        newsletters_skipped_empty=report.newsletters_skipped_empty,
        newsletters_skipped_duplicate=report.newsletters_skipped_duplicate,
        newsletters_failed=report.newsletters_failed,
        message=msg,
    )


@router.post("/verify-pipeline", response_model=PipelineVerificationResponse)
def verify_full_pipeline(
    payload: TestNewsletterRequest,
    admin: Subscriber = Depends(get_current_admin_csrf),
    db: Session = Depends(get_db),
):
    """Run backend DB check, RSS+scraper collection, and mail the newsletter strictly to the admin email."""
    pipeline_cls = globals().get("NewsCollectionPipeline") or __getattr__("NewsCollectionPipeline")
    from app.services.newsletter_service import NewsletterService

    check_database_health(db)
    dialect = db.bind.dialect.name if db.bind else "sqlite"

    collection_result = pipeline_cls(max_scrapes_per_run=5).run(
        db, enrich_via_scraper=True
    )

    recent_articles = (
        db.query(Article)
        .options(joinedload(Article.categories).joinedload(ArticleCategory.category))
        .order_by(Article.fetched_at.desc(), Article.id.desc())
        .limit(6)
        .all()
    )
    sample_articles = [
        VerificationArticleLink(
            id=art.id,
            title=art.title,
            source=art.source,
            url=art.url,
            summary=art.summary,
            extraction_status=art.extraction_status,
            categories=sorted(
                {
                    link.category.category_name
                    for link in art.categories
                    if link.category is not None
                }
            ),
        )
        for art in recent_articles
    ]

    newsletter_preview = NewsletterService().send_test_with_preview(
        db,
        admin,
        frequency=payload.frequency,
    )

    return PipelineVerificationResponse(
        backend_status="ok",
        database_status="connected",
        database_dialect=dialect,
        collector=PipelineCollectorVerification(
            status=collection_result.status,
            feeds_checked=collection_result.feeds_checked,
            feeds_succeeded=collection_result.feeds_succeeded,
            feeds_failed=collection_result.feeds_failed,
            articles_found=collection_result.articles_found,
            articles_inserted=collection_result.articles_inserted,
            articles_updated=collection_result.articles_updated,
            extraction_failures=collection_result.extraction_failures,
            unavailable_feeds=collection_result.unavailable_feeds,
            sample_articles=sample_articles,
        ),
        newsletter=PipelineNewsletterVerification(
            smtp_status=newsletter_preview["smtp_status"],
            recipient_email=newsletter_preview["recipient_email"],
            frequency=newsletter_preview["frequency"],
            subject=newsletter_preview["subject"],
            articles_included=newsletter_preview["articles_included"],
            unsubscribe_url=newsletter_preview["unsubscribe_url"],
            preferences_url=newsletter_preview["preferences_url"],
            sections=[
                VerificationNewsletterSection(
                    category_name=sec["category_name"],
                    articles=[
                        VerificationArticleLink(
                            id=art["id"],
                            title=art["title"],
                            source=art["source"],
                            url=art["url"],
                            summary=art.get("summary"),
                            published_label=art.get("published_label"),
                        )
                        for art in sec["articles"]
                    ],
                )
                for sec in newsletter_preview["sections"]
            ],
            error_message=newsletter_preview.get("error_message"),
        ),
    )


INSPECTABLE_TABLES = {
    "articles": Article,
    "categories": Category,
    "article_categories": ArticleCategory,
    "subscribers": Subscriber,
    "subscriber_preferences": SubscriberPreference,
    "subscriber_delivery_settings": SubscriberDeliverySetting,
    "collection_logs": CollectionLog,
    "feed_collection_logs": FeedCollectionLog,
    "extraction_attempt_logs": ExtractionAttemptLog,
    "email_delivery_logs": EmailDeliveryLog,
    "newsletter_logs": NewsletterLog,
    "newsletter_selection_logs": NewsletterSelectionLog,
    "authentication_sessions": AuthSession,
    "email_verification_tokens": EmailVerificationToken,
}

REDACTED_COLUMNS = {
    "password_hash",
    "session_token_hash",
    "csrf_token_hash",
    "token_hash",
}

DELETABLE_ROW_TABLES = {
    "articles",
    "collection_logs",
    "feed_collection_logs",
    "extraction_attempt_logs",
    "email_delivery_logs",
    "newsletter_logs",
    "newsletter_selection_logs",
    "subscribers",
}


def _serialize_db_row(model_cls, row_obj) -> dict:
    mapper = inspect(model_cls)
    result = {}
    for col in mapper.column_attrs:
        key = col.key
        if key in REDACTED_COLUMNS:
            result[key] = "[REDACTED]"
            continue
        val = getattr(row_obj, key)
        if isinstance(val, datetime):
            result[key] = val.isoformat()
        else:
            result[key] = val
    return result


@router.get("/db/overview", response_model=DbOverviewResponse)
def get_database_overview(
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    db_url = settings.database_url
    db_file_path = ""
    safe_db_path = ""
    database_name = "smartnews"
    size_bytes = 0
    dialect_name = db.bind.dialect.name if db.bind else "unknown"

    if db_url.startswith("sqlite:///"):
        raw_path = db_url.replace("sqlite:///", "", 1)
        resolved = Path(raw_path).resolve()
        db_file_path = str(resolved)
        safe_db_path = db_file_path
        database_name = resolved.name or "smartnews.db"
        if resolved.exists():
            size_bytes = resolved.stat().st_size
    else:
        try:
            parsed_url = make_url(db_url)
            safe_db_path = parsed_url.render_as_string(hide_password=True)
            database_name = parsed_url.database or "postgresql"
        except Exception:
            safe_db_path = dialect_name

    journal_mode = dialect_name
    if dialect_name == "sqlite":
        journal_mode = str(db.execute(text("PRAGMA journal_mode")).scalar() or "sqlite")
    elif dialect_name == "postgresql":
        journal_mode = "PostgreSQL (MVCC)"
        try:
            pg_size = db.execute(text("SELECT pg_database_size(current_database())")).scalar()
            if pg_size is not None:
                size_bytes = int(pg_size)
        except Exception:
            size_bytes = 0

    tables: list[DbTableSummary] = []
    for table_name, model_cls in INSPECTABLE_TABLES.items():
        count = db.query(func.count(model_cls.id)).scalar() or 0
        cols = [col.key for col in inspect(model_cls).column_attrs]
        tables.append(
            DbTableSummary(
                name=table_name,
                row_count=count,
                columns=cols,
            )
        )

    return DbOverviewResponse(
        database_name=database_name,
        database_path=safe_db_path or db_file_path or dialect_name,
        size_bytes=size_bytes,
        journal_mode=journal_mode,
        tables=tables,
    )


@router.get("/db/table/{table_name}", response_model=DbTableRowsResponse)
def get_database_table_rows(
    table_name: str,
    limit: int = Query(default=30, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    model_cls = INSPECTABLE_TABLES.get(table_name)
    if not model_cls:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown or uninspectable table: {table_name}",
        )

    columns = [col.key for col in inspect(model_cls).column_attrs]
    total = db.query(func.count(model_cls.id)).scalar() or 0
    rows = (
        db.query(model_cls)
        .order_by(model_cls.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return DbTableRowsResponse(
        table_name=table_name,
        columns=columns,
        rows=[_serialize_db_row(model_cls, r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.delete("/db/rows/{table_name}/{row_id}", response_model=MessageResponse)
def delete_database_row(
    table_name: str,
    row_id: int,
    request: Request,
    x_admin_password: str | None = Header(default=None),
    session_and_admin: tuple[AuthSession, Subscriber] = Depends(get_current_admin_session_csrf),
    db: Session = Depends(get_db),
):
    auth_session, admin = session_and_admin
    if table_name not in DELETABLE_ROW_TABLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Deleting rows from '{table_name}' directly is not permitted.",
        )

    settings = get_settings()
    now = datetime.now(timezone.utc)
    reauth_valid = (
        auth_session.admin_reauth_at is not None
        and (now - _as_utc(auth_session.admin_reauth_at)).total_seconds()
        <= settings.admin_reauth_ttl_seconds
    )

    if not reauth_valid:
        if not x_admin_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Recent administrator password verification is required (re-enter password to continue).",
            )
        _verify_admin_password_or_raise(
            db,
            admin=admin,
            password=x_admin_password,
            action="db_row_delete",
            target=f"{table_name}:{row_id}",
            request=request,
        )
        auth_session.admin_reauth_at = now
        db.commit()

    if table_name == "subscribers" and row_id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot delete your own active administrator account.",
        )

    model_cls = INSPECTABLE_TABLES[table_name]
    record = db.get(model_cls, row_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Record #{row_id} not found in {table_name}.",
        )

    db.delete(record)
    db.commit()
    _write_audit_log(
        db,
        admin=admin,
        action="db_row_delete",
        target=f"{table_name}:{row_id}",
        details={"table_name": table_name, "row_id": row_id},
        status_val="success",
        client_ip=_client_ip(request),
    )
    return MessageResponse(message=f"Deleted record #{row_id} from {table_name}.")


@router.post("/db/clear", response_model=DbClearResponse)
def clear_database_scope(
    payload: DbClearRequest,
    request: Request,
    admin: Subscriber = Depends(get_current_admin_csrf),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if not settings.allow_admin_db_clear:
        _write_audit_log(
            db,
            admin=admin,
            action="db_clear",
            target=f"scope:{payload.scope}",
            details={"reason": "disabled_in_environment"},
            status_val="denied",
            client_ip=_client_ip(request),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Database clear is disabled by server configuration (ALLOW_ADMIN_DB_CLEAR=false).",
        )

    if payload.confirm is not True:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required before clearing database records.",
        )

    expected_phrase = f"CLEAR {payload.scope.upper()}"
    if payload.confirmation_phrase.strip() != expected_phrase:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Confirmation phrase must match '{expected_phrase}'.",
        )

    _verify_admin_password_or_raise(
        db,
        admin=admin,
        password=payload.admin_password,
        action="db_clear",
        target=f"scope:{payload.scope}",
        request=request,
    )

    deleted_counts: dict[str, int] = {}

    if payload.scope in ("logs", "articles", "all"):
        deleted_counts["newsletter_selection_logs"] = db.query(NewsletterSelectionLog).delete()
        deleted_counts["extraction_attempt_logs"] = db.query(ExtractionAttemptLog).delete()
        deleted_counts["feed_collection_logs"] = db.query(FeedCollectionLog).delete()
        deleted_counts["email_delivery_logs"] = db.query(EmailDeliveryLog).delete()
        deleted_counts["newsletter_logs"] = db.query(NewsletterLog).delete()
        deleted_counts["collection_logs"] = db.query(CollectionLog).delete()

    if payload.scope in ("articles", "all"):
        deleted_counts["article_categories"] = db.query(ArticleCategory).delete()
        deleted_counts["articles"] = db.query(Article).delete()

    if payload.scope in ("subscribers", "all"):
        non_admin_ids = [
            row[0]
            for row in db.query(Subscriber.id)
            .filter(Subscriber.id != admin.id, Subscriber.is_admin.is_(False))
            .all()
        ]
        if non_admin_ids:
            deleted_counts["newsletter_selection_logs_sub"] = (
                db.query(NewsletterSelectionLog)
                .filter(NewsletterSelectionLog.subscriber_id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
            deleted_counts["email_verification_tokens"] = (
                db.query(EmailVerificationToken)
                .filter(EmailVerificationToken.subscriber_id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
            deleted_counts["authentication_sessions"] = (
                db.query(AuthSession)
                .filter(AuthSession.subscriber_id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
            deleted_counts["subscriber_preferences"] = (
                db.query(SubscriberPreference)
                .filter(SubscriberPreference.subscriber_id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
            deleted_counts["subscriber_delivery_settings"] = (
                db.query(SubscriberDeliverySetting)
                .filter(SubscriberDeliverySetting.subscriber_id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
            deleted_counts["subscribers"] = (
                db.query(Subscriber)
                .filter(Subscriber.id.in_(non_admin_ids))
                .delete(synchronize_session=False)
            )
        else:
            deleted_counts["subscribers"] = 0

    db.commit()
    ensure_default_categories(db)
    _write_audit_log(
        db,
        admin=admin,
        action="db_clear",
        target=f"scope:{payload.scope}",
        details={"deleted_counts": deleted_counts},
        status_val="success",
        client_ip=_client_ip(request),
    )

    return DbClearResponse(
        scope=payload.scope,
        deleted_counts=deleted_counts,
        message=f"Cleared database scope '{payload.scope}' cleanly (active admin account and categories preserved).",
    )


@router.get("/statistics", response_model=AdminStatsResponse)
def get_admin_statistics(
    _admin: Subscriber = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    ensure_default_categories(db)
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    today_start_utc = (
        datetime.now(timezone.utc)
        .astimezone(tz)
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
    )

    total_subscribers = db.query(func.count(Subscriber.id)).scalar() or 0
    verified_subscribers = (
        db.query(func.count(Subscriber.id))
        .filter(Subscriber.is_verified.is_(True))
        .scalar()
        or 0
    )
    active_subscribers = (
        db.query(func.count(Subscriber.id))
        .filter(Subscriber.is_verified.is_(True), Subscriber.is_active.is_(True))
        .scalar()
        or 0
    )

    total_articles = db.query(func.count(Article.id)).scalar() or 0
    articles_today = (
        db.query(func.count(Article.id))
        .filter(Article.fetched_at >= today_start_utc)
        .scalar()
        or 0
    )

    cat_rows = (
        db.query(
            Category.category_name,
            func.count(ArticleCategory.article_id).label("count"),
        )
        .outerjoin(ArticleCategory, ArticleCategory.category_id == Category.id)
        .group_by(Category.id, Category.category_name)
        .order_by(Category.id.asc())
        .all()
    )

    last_collection = (
        db.query(CollectionLog)
        .order_by(CollectionLog.started_at.desc())
        .first()
    )
    failed_collections = (
        db.query(func.count(CollectionLog.id))
        .filter(CollectionLog.collection_status == "failed")
        .scalar()
        or 0
    )

    total_newsletters_sent = (
        db.query(func.count(NewsletterLog.id))
        .filter(NewsletterLog.delivery_status == "smtp_accepted")
        .scalar()
        or 0
    )
    failed_newsletters = (
        db.query(func.count(NewsletterLog.id))
        .filter(NewsletterLog.delivery_status == "failed")
        .scalar()
        or 0
    )
    successful_emails = (
        db.query(func.count(EmailDeliveryLog.id))
        .filter(EmailDeliveryLog.delivery_status == "smtp_accepted")
        .scalar()
        or 0
    )
    failed_emails = (
        db.query(func.count(EmailDeliveryLog.id))
        .filter(EmailDeliveryLog.delivery_status == "failed")
        .scalar()
        or 0
    )

    # Part E Intelligence & Extraction Statistics
    successful_feed_collections = (
        db.query(func.count(FeedCollectionLog.id))
        .filter(FeedCollectionLog.status.in_(("success", "empty")))
        .scalar()
        or 0
    )
    failed_feed_collections = (
        db.query(func.count(FeedCollectionLog.id))
        .filter(FeedCollectionLog.status == "failed")
        .scalar()
        or 0
    )
    extracted_articles_count = (
        db.query(func.count(Article.id))
        .filter(Article.extraction_status == "enriched")
        .scalar()
        or 0
    )
    partial_articles_count = (
        db.query(func.count(Article.id))
        .filter(Article.quality_status == "PARTIAL")
        .scalar()
        or 0
    )
    failed_extractions_count = (
        db.query(func.count(Article.id))
        .filter(Article.quality_status == "FAILED")
        .scalar()
        or 0
    )
    fallback_extraction_count = (
        db.query(func.count(Article.id))
        .filter(Article.extraction_method.in_(("readability", "beautifulsoup", "rss_fallback")))
        .scalar()
        or 0
    )
    duplicates_detected_count = (
        db.query(func.count(Article.id))
        .filter(Article.is_duplicate.is_(True))
        .scalar()
        or 0
    )

    imp_rows = (
        db.query(
            Article.importance_level,
            func.count(Article.id).label("count"),
        )
        .group_by(Article.importance_level)
        .all()
    )
    imp_lookup = {row.importance_level: row.count for row in imp_rows}
    importance_level_counts = [
        ImportanceLevelStat(importance_level=lvl, count=imp_lookup.get(lvl, 0))
        for lvl in ("CRITICAL", "HIGH", "MEDIUM", "LOW")
    ]

    newsletter_articles_selected = (
        db.query(func.count(NewsletterSelectionLog.id))
        .filter(NewsletterSelectionLog.decision == "selected")
        .scalar()
        or 0
    )
    newsletter_articles_excluded = (
        db.query(func.count(NewsletterSelectionLog.id))
        .filter(NewsletterSelectionLog.decision == "excluded")
        .scalar()
        or 0
    )
    excl_rows = (
        db.query(
            NewsletterSelectionLog.reason,
            func.count(NewsletterSelectionLog.id).label("count"),
        )
        .filter(NewsletterSelectionLog.decision == "excluded")
        .group_by(NewsletterSelectionLog.reason)
        .order_by(func.count(NewsletterSelectionLog.id).desc())
        .limit(8)
        .all()
    )

    # Part F: Continuous Monitoring Windows & Newsletter Frequency Summaries
    now_utc = datetime.now(timezone.utc)
    last_successful_col = (
        db.query(CollectionLog)
        .filter(CollectionLog.collection_status.in_(("success", "partial_success")))
        .order_by(CollectionLog.started_at.desc())
        .first()
    )
    interval_mins = max(1, settings.news_collection_interval_minutes)
    if last_collection:
        ref_start = last_collection.started_at
        if ref_start.tzinfo is None:
            ref_start = ref_start.replace(tzinfo=timezone.utc)
        next_collection_time = max(now_utc, ref_start + timedelta(minutes=interval_mins))
    else:
        next_collection_time = now_utc + timedelta(minutes=interval_mins)

    newly_discovered_articles = (
        db.query(func.count(Article.id))
        .filter(Article.extraction_status == "discovered")
        .scalar()
        or 0
    )
    articles_awaiting_retry = (
        db.query(func.count(Article.id))
        .filter(
            Article.is_permanently_blocked.is_(False),
            Article.extraction_status.in_(("discovered", "rss_only")),
            Article.retry_count < settings.retry_queue_max_attempts,
            Article.next_retry_at.is_not(None),
        )
        .scalar()
        or 0
    )
    cutoff_24h = now_utc - timedelta(hours=24)
    cutoff_7d = now_utc - timedelta(days=7)
    month_start_utc = (
        now_utc.astimezone(tz)
        .replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
    )
    articles_last_24h = (
        db.query(func.count(Article.id))
        .filter(func.coalesce(Article.published_at, Article.fetched_at) >= cutoff_24h)
        .scalar()
        or 0
    )
    articles_last_7d = (
        db.query(func.count(Article.id))
        .filter(func.coalesce(Article.published_at, Article.fetched_at) >= cutoff_7d)
        .scalar()
        or 0
    )
    articles_current_month = (
        db.query(func.count(Article.id))
        .filter(func.coalesce(Article.published_at, Article.fetched_at) >= month_start_utc)
        .scalar()
        or 0
    )

    from app.collectors.rss_collector import DEFAULT_RSS_SOURCES
    from app.services.email_service import EmailService
    from app.services.newsletter_service import compute_delivery_period

    frequency_summaries: list[FrequencyMonitoringStat] = []
    for freq in ("daily", "weekly", "monthly"):
        p_start, p_end = compute_delivery_period(freq, now_utc=now_utc, tz_name=settings.timezone)
        eligible_in_win = (
            db.query(func.count(Article.id))
            .filter(
                Article.is_duplicate.is_(False),
                Article.is_qualified.is_(True),
                Article.published_at.is_not(None),
                Article.published_at >= p_start,
                Article.published_at < p_end,
            )
            .scalar()
            or 0
        )
        latest_nl = (
            db.query(NewsletterLog)
            .filter(NewsletterLog.frequency == freq)
            .order_by(NewsletterLog.sent_at.desc())
            .first()
        )
        subs_processed = (
            db.query(func.count(NewsletterLog.id))
            .filter(NewsletterLog.frequency == freq)
            .scalar()
            or 0
        )
        freq_ok_emails = (
            db.query(func.count(EmailDeliveryLog.id))
            .filter(
                EmailDeliveryLog.frequency == freq,
                EmailDeliveryLog.delivery_status == "smtp_accepted",
            )
            .scalar()
            or 0
        )
        freq_fail_emails = (
            db.query(func.count(EmailDeliveryLog.id))
            .filter(
                EmailDeliveryLog.frequency == freq,
                EmailDeliveryLog.delivery_status == "failed",
            )
            .scalar()
            or 0
        )
        freq_log_ids = [
            r[0]
            for r in db.query(NewsletterLog.id).filter(NewsletterLog.frequency == freq).all()
        ]
        sel_count = 0
        excl_dups = 0
        excl_old = 0
        excl_low = 0
        if freq_log_ids:
            sel_count = (
                db.query(func.count(NewsletterSelectionLog.id))
                .filter(
                    NewsletterSelectionLog.newsletter_log_id.in_(freq_log_ids),
                    NewsletterSelectionLog.decision == "selected",
                )
                .scalar()
                or 0
            )
            excl_dups = (
                db.query(func.count(NewsletterSelectionLog.id))
                .filter(
                    NewsletterSelectionLog.newsletter_log_id.in_(freq_log_ids),
                    NewsletterSelectionLog.decision == "excluded",
                    NewsletterSelectionLog.reason.ilike("%duplicate%"),
                )
                .scalar()
                or 0
            )
            excl_old = (
                db.query(func.count(NewsletterSelectionLog.id))
                .filter(
                    NewsletterSelectionLog.newsletter_log_id.in_(freq_log_ids),
                    NewsletterSelectionLog.decision == "excluded",
                    (
                        NewsletterSelectionLog.reason.ilike("%window%")
                        | NewsletterSelectionLog.reason.ilike("%unknown publication%")
                    ),
                )
                .scalar()
                or 0
            )
            excl_low = (
                db.query(func.count(NewsletterSelectionLog.id))
                .filter(
                    NewsletterSelectionLog.newsletter_log_id.in_(freq_log_ids),
                    NewsletterSelectionLog.decision == "excluded",
                    NewsletterSelectionLog.reason.ilike("%importance%"),
                )
                .scalar()
                or 0
            )

        frequency_summaries.append(
            FrequencyMonitoringStat(
                frequency=freq,
                period_start=p_start,
                period_end=p_end,
                eligible_articles=eligible_in_win,
                last_run_at=latest_nl.sent_at if latest_nl else None,
                last_status=latest_nl.delivery_status if latest_nl else "never_run",
                subscribers_processed=subs_processed,
                articles_selected=sel_count,
                successful_emails=freq_ok_emails,
                failed_emails=freq_fail_emails,
                excluded_duplicates=excl_dups,
                excluded_old=excl_old,
                excluded_low_importance=excl_low,
            )
        )

    email_service = EmailService()
    return AdminStatsResponse(
        total_subscribers=total_subscribers,
        verified_subscribers=verified_subscribers,
        active_subscribers=active_subscribers,
        total_articles=total_articles,
        articles_collected_today=articles_today,
        category_counts=[
            CategoryArticleStat(category_name=row.category_name, count=row.count)
            for row in cat_rows
        ],
        last_collection_time=last_collection.started_at if last_collection else None,
        last_successful_collection_time=(
            last_successful_col.started_at if last_successful_col else None
        ),
        next_scheduled_collection_time=next_collection_time,
        news_collection_interval_minutes=interval_mins,
        last_collection_status=(
            last_collection.collection_status if last_collection else None
        ),
        failed_collections=failed_collections,
        total_newsletters_sent=total_newsletters_sent,
        failed_newsletters=failed_newsletters,
        failed_emails=failed_emails,
        smtp=SmtpStatusResponse(
            configured=email_service.is_configured(),
            host=settings.smtp_host or "Not set",
            port=settings.smtp_port,
            from_email=settings.smtp_from_email,
            from_name=settings.smtp_from_name,
            use_tls=settings.smtp_use_tls,
            use_ssl=settings.smtp_use_ssl,
        ),
        total_rss_feeds=len(DEFAULT_RSS_SOURCES),
        successful_feed_collections=successful_feed_collections,
        failed_feed_collections=failed_feed_collections,
        newly_discovered_articles=newly_discovered_articles,
        extracted_articles_count=extracted_articles_count,
        partial_articles_count=partial_articles_count,
        failed_extractions_count=failed_extractions_count,
        fallback_extraction_count=fallback_extraction_count,
        duplicates_detected_count=duplicates_detected_count,
        articles_last_24h=articles_last_24h,
        articles_last_7d=articles_last_7d,
        articles_current_month=articles_current_month,
        articles_awaiting_retry=articles_awaiting_retry,
        importance_level_counts=importance_level_counts,
        newsletter_articles_selected=newsletter_articles_selected,
        newsletter_articles_excluded=newsletter_articles_excluded,
        exclusion_reasons=[
            ExclusionReasonStat(reason=row.reason, count=row.count)
            for row in excl_rows
        ],
        successful_emails=successful_emails,
        frequency_summaries=frequency_summaries,
    )


def __getattr__(name: str):
    if name == "NewsCollectionPipeline":
        from app.services.news_pipeline import NewsCollectionPipeline

        return NewsCollectionPipeline
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

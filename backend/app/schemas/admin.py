from datetime import datetime
from pydantic import BaseModel, Field


class CategoryArticleStat(BaseModel):
    category_name: str
    count: int


class ImportanceLevelStat(BaseModel):
    importance_level: str
    count: int


class ExclusionReasonStat(BaseModel):
    reason: str
    count: int


class FrequencyMonitoringStat(BaseModel):
    frequency: str
    period_start: datetime
    period_end: datetime
    eligible_articles: int = 0
    last_run_at: datetime | None = None
    last_status: str | None = None
    subscribers_processed: int = 0
    articles_selected: int = 0
    successful_emails: int = 0
    failed_emails: int = 0
    excluded_duplicates: int = 0
    excluded_old: int = 0
    excluded_low_importance: int = 0


class SmtpStatusResponse(BaseModel):
    configured: bool
    host: str
    port: int
    from_email: str
    from_name: str
    use_tls: bool
    use_ssl: bool


class AdminStatsResponse(BaseModel):
    total_subscribers: int
    verified_subscribers: int
    active_subscribers: int
    total_articles: int
    articles_collected_today: int
    category_counts: list[CategoryArticleStat]
    last_collection_time: datetime | None = None
    last_successful_collection_time: datetime | None = None
    next_scheduled_collection_time: datetime | None = None
    news_collection_interval_minutes: int = 60
    last_collection_status: str | None = None
    failed_collections: int
    total_newsletters_sent: int
    failed_newsletters: int
    failed_emails: int
    smtp: SmtpStatusResponse
    # Extended Part E/F intelligence, monitoring & window metrics
    total_rss_feeds: int = 0
    successful_feed_collections: int = 0
    failed_feed_collections: int = 0
    newly_discovered_articles: int = 0
    extracted_articles_count: int = 0
    partial_articles_count: int = 0
    failed_extractions_count: int = 0
    fallback_extraction_count: int = 0
    duplicates_detected_count: int = 0
    articles_last_24h: int = 0
    articles_last_7d: int = 0
    articles_current_month: int = 0
    articles_awaiting_retry: int = 0
    importance_level_counts: list[ImportanceLevelStat] = []
    newsletter_articles_selected: int = 0
    newsletter_articles_excluded: int = 0
    exclusion_reasons: list[ExclusionReasonStat] = []
    successful_emails: int = 0
    frequency_summaries: list[FrequencyMonitoringStat] = []


class NewsletterLogResponse(BaseModel):
    id: int
    subscriber_id: int
    subscriber_email: str
    frequency: str
    period_start: datetime
    period_end: datetime
    sent_at: datetime
    delivery_status: str
    is_recovered_run: bool = False
    articles_selected: int = 0
    articles_excluded: int = 0
    error_message: str | None = None


class CollectionLogResponse(BaseModel):
    id: int
    started_at: datetime
    completed_at: datetime | None = None
    feeds_checked: int
    articles_found: int
    articles_inserted: int
    extraction_failures: int
    collection_status: str
    error_message: str | None = None


class SubscriberSummaryResponse(BaseModel):
    id: int
    full_name: str
    email: str
    is_verified: bool
    is_active: bool
    is_admin: bool
    delivery_frequency: str
    categories: list[str]
    created_at: datetime


class EmailLogResponse(BaseModel):
    id: int
    subscriber_id: int
    subscriber_email: str
    article_id: int | None = None
    article_title: str
    sent_at: datetime
    delivery_status: str
    error_message: str | None = None


class TestNewsletterRequest(BaseModel):
    subscriber_id: int | None = None
    frequency: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")


class ManualCollectionResponse(BaseModel):
    collection_log_id: int
    status: str
    feeds_checked: int
    feeds_succeeded: int
    feeds_failed: int
    articles_found: int
    articles_inserted: int
    articles_updated: int
    extraction_failures: int


class VerificationArticleLink(BaseModel):
    id: int
    title: str
    source: str
    url: str
    summary: str | None = None
    published_label: str | None = None
    extraction_status: str | None = None
    categories: list[str] = []


class VerificationNewsletterSection(BaseModel):
    category_name: str
    articles: list[VerificationArticleLink]


class PipelineCollectorVerification(BaseModel):
    status: str
    feeds_checked: int
    feeds_succeeded: int
    feeds_failed: int
    articles_found: int
    articles_inserted: int
    articles_updated: int
    extraction_failures: int
    unavailable_feeds: list[dict[str, str]]
    sample_articles: list[VerificationArticleLink]


class PipelineNewsletterVerification(BaseModel):
    smtp_status: str
    recipient_email: str
    frequency: str
    subject: str
    articles_included: int
    unsubscribe_url: str
    preferences_url: str
    sections: list[VerificationNewsletterSection]
    error_message: str | None = None


class PipelineVerificationResponse(BaseModel):
    backend_status: str
    database_status: str
    database_dialect: str
    collector: PipelineCollectorVerification
    newsletter: PipelineNewsletterVerification


class DbTableSummary(BaseModel):
    name: str
    row_count: int
    columns: list[str]


class DbOverviewResponse(BaseModel):
    database_name: str
    database_path: str
    size_bytes: int
    journal_mode: str
    tables: list[DbTableSummary]


class DbTableRowsResponse(BaseModel):
    table_name: str
    columns: list[str]
    rows: list[dict]
    total: int
    limit: int
    offset: int


class DbClearRequest(BaseModel):
    scope: str = Field(pattern="^(articles|logs|subscribers|all)$")
    confirm: bool
    confirmation_phrase: str = Field(min_length=1, max_length=64)
    admin_password: str = Field(min_length=1, max_length=128)


class DbClearResponse(BaseModel):
    scope: str
    deleted_counts: dict[str, int]
    message: str


class NewsletterDispatchRequest(BaseModel):
    frequency: str = Field(default="daily", pattern="^(daily|weekly|monthly)$")
    admin_password: str = Field(min_length=1, max_length=128)


class NewsletterRecipientPreviewResponse(BaseModel):
    frequency: str
    recipient_count: int
    active_subscribers_total: int
    period_start: datetime
    period_end: datetime


class AdminReauthRequest(BaseModel):
    admin_password: str = Field(min_length=1, max_length=128)


class AdminReauthResponse(BaseModel):
    reauth_valid_seconds: int
    expires_at: datetime
    message: str


class NewsletterDispatchResponse(BaseModel):
    frequency: str
    subscribers_targeted: int
    newsletters_sent: int
    newsletters_skipped_empty: int
    newsletters_skipped_duplicate: int
    newsletters_failed: int
    message: str


class ArticleInspectionResponse(BaseModel):
    id: int
    title: str
    source: str
    url: str
    categories: list[str]
    extraction_status: str
    extraction_method: str
    extraction_error: str | None = None
    retry_count: int = 0
    quality_score: float = 0.0
    quality_status: str = "PARTIAL"
    missing_fields: list[str] = []
    importance_score: float = 0.0
    importance_level: str = "LOW"
    impact_score: float = 0.0
    novelty_score: float = 0.0
    source_credibility_score: float = 0.0
    relevance_score: float = 0.0
    timeliness_score: float = 0.0
    coverage_score: float = 0.0
    coverage_count: int = 1
    importance_reason: str | None = None
    is_duplicate: bool = False
    duplicate_of_id: int | None = None
    duplicate_reason: str | None = None
    is_qualified: bool = True
    qualification_reason: str | None = None
    published_at: datetime | None = None
    updated_at_source: datetime | None = None
    discovered_at: datetime | None = None
    extracted_at: datetime | None = None
    last_checked_at: datetime | None = None
    is_date_known: bool = True
    next_retry_at: datetime | None = None
    is_permanently_blocked: bool = False
    story_update_count: int = 0
    fetched_at: datetime


class FeedCollectionLogResponse(BaseModel):
    id: int
    collection_log_id: int | None = None
    feed_name: str
    feed_url: str
    primary_category: str
    status: str
    articles_discovered: int
    retry_count: int
    http_status: int | None = None
    error_message: str | None = None
    duration_ms: int
    created_at: datetime


class NewsletterSelectionLogResponse(BaseModel):
    id: int
    newsletter_log_id: int | None = None
    subscriber_id: int | None = None
    article_id: int | None = None
    decision: str
    reason: str
    importance_score: float
    importance_level: str
    quality_score: float
    created_at: datetime

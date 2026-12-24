import os
import secrets
from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Auvyrix API"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./smartnews.db"

    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    allowed_origins: str = ""

    session_expire_hours: int = 168
    verification_token_expire_hours: int = 24
    password_reset_token_expire_minutes: int = 45
    admin_reauth_ttl_seconds: int = 300
    allow_admin_db_clear: bool = False
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    @property
    def effective_cookie_secure(self) -> bool:
        return (
            self.cookie_secure
            or self.app_env.lower() == "production"
            or self.frontend_url.lower().startswith("https://")
            or bool(os.environ.get("VERCEL"))
        )
    session_cookie_name: str = "smartnews_session"
    csrf_cookie_name: str = "smartnews_csrf"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "noreply@auvyrix.local"
    smtp_from_name: str = "Auvyrix"
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: int = 15
    smtp_max_retries: int = 2

    timezone: str = "Asia/Kolkata"
    collection_hour: int = 6
    collection_minute: int = 0
    collection_interval_hours: int = 2
    news_collection_interval_minutes: int = 60
    daily_newsletter_hour: int = 6
    daily_newsletter_minute: int = 30
    weekly_newsletter_day: str = "mon"
    weekly_newsletter_hour: int = 7
    weekly_newsletter_minute: int = 0
    monthly_newsletter_day: int = 1
    monthly_newsletter_hour: int = 7
    monthly_newsletter_minute: int = 0
    missed_run_recovery_enabled: bool = True
    missed_run_max_lookback_periods: int = 3
    enable_embedded_scheduler: bool = False
    cron_secret: str = ""
    serve_frontend_dist: bool = True

    scraper_request_timeout: int = 10
    scraper_max_bytes: int = 2_097_152
    scraper_delay_seconds: float = 0.5
    scraper_max_retries: int = 2
    retry_queue_max_attempts: int = 3
    retry_backoff_base_minutes: int = 15
    rss_request_timeout: int = 10
    rss_max_retries: int = 2
    max_articles_per_feed: int = 25
    max_scrapes_per_run: int = 45
    initial_article_window_hours: int = 24
    late_arrival_grace_hours: int = 12
    allow_undated_articles_in_newsletter: bool = False
    cross_frequency_repeat_policy: str = "no_repeat"

    # One-week (168h) article retention and safe cleanup
    article_retention_hours: int = 168
    article_cleanup_enabled: bool = True
    article_cleanup_dry_run: bool = True
    article_cleanup_hour: int = 7
    article_cleanup_minute: int = 30
    article_cleanup_batch_size: int = 100

    # Deduplication thresholds
    dedup_title_similarity_threshold: float = 0.72
    dedup_content_similarity_threshold: float = 0.65

    # Quality & Importance scoring configuration
    quality_min_qualified_score: float = 40.0
    importance_weight_impact: float = 0.30
    importance_weight_novelty: float = 0.20
    importance_weight_credibility: float = 0.15
    importance_weight_relevance: float = 0.15
    importance_weight_timeliness: float = 0.10
    importance_weight_coverage: float = 0.10

    importance_threshold_critical: float = 85.0
    importance_threshold_high: float = 70.0
    importance_threshold_medium: float = 50.0

    # Dynamic newsletter selection safeguards (subscriber-count independent)
    # newsletter_min_articles backfills up to 25 unread stories in chosen categories when < 25 match.
    # Set newsletter_max_articles = 0 to allow all qualified stories (bounded only by newsletter_max_html_bytes).
    newsletter_min_importance_score: float = 50.0
    newsletter_min_quality_score: float = 40.0
    newsletter_min_articles: int = 25
    newsletter_max_articles: int = 0
    newsletter_max_html_bytes: int = 180_000

    rate_limit_enabled: bool = True

    def cors_origins(self) -> List[str]:
        origins = {self.frontend_url.rstrip("/")}
        if self.frontend_url.startswith("http://localhost:"):
            origins.add(self.frontend_url.replace("localhost", "127.0.0.1").rstrip("/"))
        elif self.frontend_url.startswith("http://127.0.0.1:"):
            origins.add(self.frontend_url.replace("127.0.0.1", "localhost").rstrip("/"))
        if self.allowed_origins:
            for item in self.allowed_origins.split(","):
                cleaned = item.strip().rstrip("/")
                if cleaned:
                    origins.add(cleaned)
        return sorted(origins)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

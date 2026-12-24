from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EmailDeliveryLog(Base):
    __tablename__ = "email_delivery_logs"
    __table_args__ = (
        UniqueConstraint("subscriber_id", "article_id", name="uq_email_delivery_subscriber_article"),
        Index("ix_email_delivery_logs_subscriber_id", "subscriber_id"),
        Index("ix_email_delivery_logs_article_id", "article_id"),
        Index("ix_email_delivery_logs_sent_at", "sent_at"),
        Index("ix_email_delivery_logs_newsletter_log_id", "newsletter_log_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscriber_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="SET NULL"), nullable=True
    )
    newsletter_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("newsletter_logs.id", ondelete="SET NULL"), nullable=True
    )
    frequency: Mapped[str | None] = mapped_column(String(20), nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    subscriber: Mapped["Subscriber"] = relationship(back_populates="email_delivery_logs")
    article: Mapped["Article | None"] = relationship(back_populates="delivery_logs")


class NewsletterLog(Base):
    __tablename__ = "newsletter_logs"
    __table_args__ = (
        UniqueConstraint(
            "subscriber_id",
            "frequency",
            "period_start",
            "period_end",
            name="uq_newsletter_subscriber_period",
        ),
        Index("ix_newsletter_logs_subscriber_id", "subscriber_id"),
        Index("ix_newsletter_logs_sent_at", "sent_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscriber_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=False
    )
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False)
    is_recovered_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    articles_selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    articles_excluded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    subscriber: Mapped["Subscriber"] = relationship(back_populates="newsletter_logs")


class CollectionLog(Base):
    __tablename__ = "collection_logs"
    __table_args__ = (Index("ix_collection_logs_started_at", "started_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    feeds_checked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feeds_succeeded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    feeds_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    articles_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    articles_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extraction_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fallback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    qualified_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    collection_status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeedCollectionLog(Base):
    __tablename__ = "feed_collection_logs"
    __table_args__ = (
        Index("ix_feed_collection_logs_collection_id", "collection_log_id"),
        Index("ix_feed_collection_logs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    collection_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("collection_logs.id", ondelete="CASCADE"), nullable=True
    )
    feed_name: Mapped[str] = mapped_column(String(160), nullable=False)
    feed_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    primary_category: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    articles_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ExtractionAttemptLog(Base):
    __tablename__ = "extraction_attempt_logs"
    __table_args__ = (
        Index("ix_extraction_attempt_logs_collection_id", "collection_log_id"),
        Index("ix_extraction_attempt_logs_article_id", "article_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    collection_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("collection_logs.id", ondelete="CASCADE"), nullable=True
    )
    article_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="SET NULL"), nullable=True
    )
    article_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    strategy: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    content_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class NewsletterSelectionLog(Base):
    __tablename__ = "newsletter_selection_logs"
    __table_args__ = (
        Index("ix_newsletter_selection_logs_newsletter_id", "newsletter_log_id"),
        Index("ix_newsletter_selection_logs_subscriber_id", "subscriber_id"),
        Index("ix_newsletter_selection_logs_article_id", "article_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    newsletter_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("newsletter_logs.id", ondelete="CASCADE"), nullable=True
    )
    subscriber_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="CASCADE"), nullable=True
    )
    article_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="SET NULL"), nullable=True
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    importance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    importance_level: Mapped[str] = mapped_column(String(24), nullable=False, default="LOW")
    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = (
        Index("ix_admin_audit_logs_admin_id", "admin_id"),
        Index("ix_admin_audit_logs_action", "action"),
        Index("ix_admin_audit_logs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    admin_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("subscribers.id", ondelete="SET NULL"), nullable=True
    )
    admin_email: Mapped[str] = mapped_column(String(254), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="success")
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class NewsletterDispatchLock(Base):
    __tablename__ = "newsletter_dispatch_locks"
    __table_args__ = (
        Index("ix_newsletter_dispatch_locks_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dispatch_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_by: Mapped[str] = mapped_column(String(254), nullable=False)
    locked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

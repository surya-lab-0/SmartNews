from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)

    subscriber_preferences: Mapped[list["SubscriberPreference"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )
    article_categories: Mapped[list["ArticleCategory"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        Index("ix_articles_published_at", "published_at"),
        Index("ix_articles_fetched_at", "fetched_at"),
        Index("ix_articles_importance_score", "importance_score"),
        Index("ix_articles_importance_level", "importance_level"),
        Index("ix_articles_extraction_status", "extraction_status"),
        Index("ix_articles_next_retry_at", "next_retry_at"),
        Index("ix_articles_is_qualified", "is_qualified"),
        Index("ix_articles_is_duplicate", "is_duplicate"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False, unique=True, index=True)
    source: Mapped[str] = mapped_column(String(160), nullable=False, default="Unknown")
    publisher: Mapped[str | None] = mapped_column(String(160), nullable=True)
    author: Mapped[str | None] = mapped_column(String(160), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at_source: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    is_date_known: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    story_update_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extraction_status: Mapped[str] = mapped_column(String(32), nullable=False, default="rss_only")
    extraction_method: Mapped[str] = mapped_column(String(32), nullable=False, default="rss_fallback")
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_permanently_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    quality_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    quality_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PARTIAL")
    missing_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    importance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    importance_level: Mapped[str] = mapped_column(String(24), nullable=False, default="LOW")
    impact_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    novelty_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    source_credibility_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    timeliness_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    coverage_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    importance_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="SET NULL"), nullable=True
    )
    duplicate_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_qualified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    qualification_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    coverage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    categories: Mapped[list["ArticleCategory"]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )
    delivery_logs: Mapped[list["EmailDeliveryLog"]] = relationship(
        back_populates="article", cascade="all, delete-orphan"
    )


class ArticleCategory(Base):
    __tablename__ = "article_categories"
    __table_args__ = (
        UniqueConstraint("article_id", "category_id", name="uq_article_category"),
        Index("ix_article_categories_article_id", "article_id"),
        Index("ix_article_categories_category_id", "category_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    article_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    article: Mapped["Article"] = relationship(back_populates="categories")
    category: Mapped["Category"] = relationship(back_populates="article_categories")

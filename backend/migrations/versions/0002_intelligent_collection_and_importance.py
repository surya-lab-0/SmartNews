"""Add intelligent collection, extraction quality, importance scoring, and selection logs.

Revision ID: 0002_intelligent_collection
Revises: 0001_initial_schema
Create Date: 2026-12-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_intelligent_collection"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("articles") as batch_op:
        batch_op.add_column(sa.Column("original_url", sa.String(length=2048), nullable=True))
        batch_op.add_column(sa.Column("publisher", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("description", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("image_url", sa.String(length=2048), nullable=True))
        batch_op.add_column(
            sa.Column(
                "extraction_method",
                sa.String(length=32),
                nullable=False,
                server_default="rss_fallback",
            )
        )
        batch_op.add_column(sa.Column("extraction_error", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("quality_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column(
                "quality_status", sa.String(length=24), nullable=False, server_default="PARTIAL"
            )
        )
        batch_op.add_column(sa.Column("missing_fields_json", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("importance_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column(
                "importance_level", sa.String(length=24), nullable=False, server_default="LOW"
            )
        )
        batch_op.add_column(
            sa.Column("impact_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("novelty_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("source_credibility_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("timeliness_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("coverage_score", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(sa.Column("importance_reason", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("category_confidence", sa.Float(), nullable=False, server_default="0.0")
        )
        batch_op.add_column(
            sa.Column("is_duplicate", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("duplicate_of_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("duplicate_reason", sa.String(length=64), nullable=True))
        batch_op.add_column(
            sa.Column("is_qualified", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.add_column(sa.Column("qualification_reason", sa.String(length=255), nullable=True))
        batch_op.add_column(
            sa.Column("coverage_count", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.create_foreign_key(
            "fk_articles_duplicate_of_id",
            "articles",
            ["duplicate_of_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_articles_importance_score", ["importance_score"])
        batch_op.create_index("ix_articles_importance_level", ["importance_level"])
        batch_op.create_index("ix_articles_is_qualified", ["is_qualified"])
        batch_op.create_index("ix_articles_is_duplicate", ["is_duplicate"])

    # Backfill synced columns for existing rows before enforcing NOT NULL on discovered_at
    op.execute(
        """
        UPDATE articles
        SET original_url = COALESCE(original_url, url),
            publisher = COALESCE(publisher, source),
            description = COALESCE(description, summary),
            discovered_at = COALESCE(discovered_at, fetched_at),
            extraction_method = CASE
                WHEN extraction_status = 'enriched' THEN 'trafilatura'
                ELSE 'rss_fallback'
            END,
            quality_score = CASE
                WHEN content IS NOT NULL AND length(content) >= 200 THEN 80.0
                WHEN summary IS NOT NULL AND length(summary) >= 30 THEN 55.0
                ELSE 40.0
            END,
            quality_status = CASE
                WHEN content IS NOT NULL AND length(content) >= 200 THEN 'HIGH_QUALITY'
                WHEN summary IS NOT NULL AND length(summary) >= 30 THEN 'ACCEPTABLE'
                ELSE 'PARTIAL'
            END,
            importance_score = CASE
                WHEN content IS NOT NULL AND length(content) >= 200 THEN 62.0
                ELSE 52.0
            END,
            importance_level = 'MEDIUM',
            importance_reason = 'Backfilled from prior SmartNews collection baseline'
        """
    )

    with op.batch_alter_table("articles") as batch_op:
        batch_op.alter_column("discovered_at", existing_type=sa.DateTime(timezone=True), nullable=False)

    with op.batch_alter_table("article_categories") as batch_op:
        batch_op.add_column(
            sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0")
        )
        batch_op.add_column(
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    with op.batch_alter_table("email_delivery_logs") as batch_op:
        batch_op.add_column(sa.Column("newsletter_log_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_email_delivery_logs_newsletter_log_id",
            "newsletter_logs",
            ["newsletter_log_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_email_delivery_logs_newsletter_log_id", ["newsletter_log_id"])

    op.execute(
        """
        UPDATE email_delivery_logs
        SET delivered_at = sent_at
        WHERE delivery_status = 'sent' AND delivered_at IS NULL
        """
    )

    with op.batch_alter_table("collection_logs") as batch_op:
        batch_op.add_column(
            sa.Column("feeds_succeeded", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("feeds_failed", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("fallback_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("duplicates_detected", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("qualified_articles", sa.Integer(), nullable=False, server_default="0")
        )

    op.create_table(
        "feed_collection_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("collection_log_id", sa.Integer(), nullable=True),
        sa.Column("feed_name", sa.String(length=160), nullable=False),
        sa.Column("feed_url", sa.String(length=2048), nullable=False),
        sa.Column("primary_category", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("articles_discovered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["collection_log_id"], ["collection_logs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feed_collection_logs_collection_id", "feed_collection_logs", ["collection_log_id"])
    op.create_index("ix_feed_collection_logs_created_at", "feed_collection_logs", ["created_at"])

    op.create_table(
        "extraction_attempt_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("collection_log_id", sa.Integer(), nullable=True),
        sa.Column("article_id", sa.Integer(), nullable=True),
        sa.Column("article_url", sa.String(length=2048), nullable=False),
        sa.Column("strategy", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("content_length", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["collection_log_id"], ["collection_logs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extraction_attempt_logs_collection_id", "extraction_attempt_logs", ["collection_log_id"])
    op.create_index("ix_extraction_attempt_logs_article_id", "extraction_attempt_logs", ["article_id"])

    op.create_table(
        "newsletter_selection_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("newsletter_log_id", sa.Integer(), nullable=True),
        sa.Column("subscriber_id", sa.Integer(), nullable=True),
        sa.Column("article_id", sa.Integer(), nullable=True),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("importance_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("importance_level", sa.String(length=24), nullable=False, server_default="LOW"),
        sa.Column("quality_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["articles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["newsletter_log_id"], ["newsletter_logs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscriber_id"], ["subscribers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_newsletter_selection_logs_newsletter_id", "newsletter_selection_logs", ["newsletter_log_id"])
    op.create_index("ix_newsletter_selection_logs_subscriber_id", "newsletter_selection_logs", ["subscriber_id"])
    op.create_index("ix_newsletter_selection_logs_article_id", "newsletter_selection_logs", ["article_id"])


def downgrade() -> None:
    op.drop_table("newsletter_selection_logs")
    op.drop_table("extraction_attempt_logs")
    op.drop_table("feed_collection_logs")

    with op.batch_alter_table("collection_logs") as batch_op:
        batch_op.drop_column("qualified_articles")
        batch_op.drop_column("duplicates_detected")
        batch_op.drop_column("fallback_count")
        batch_op.drop_column("feeds_failed")
        batch_op.drop_column("feeds_succeeded")

    with op.batch_alter_table("email_delivery_logs") as batch_op:
        batch_op.drop_index("ix_email_delivery_logs_newsletter_log_id")
        batch_op.drop_constraint("fk_email_delivery_logs_newsletter_log_id", type_="foreignkey")
        batch_op.drop_column("delivered_at")
        batch_op.drop_column("newsletter_log_id")

    with op.batch_alter_table("article_categories") as batch_op:
        batch_op.drop_column("is_primary")
        batch_op.drop_column("confidence")

    with op.batch_alter_table("articles") as batch_op:
        batch_op.drop_index("ix_articles_is_duplicate")
        batch_op.drop_index("ix_articles_is_qualified")
        batch_op.drop_index("ix_articles_importance_level")
        batch_op.drop_index("ix_articles_importance_score")
        batch_op.drop_constraint("fk_articles_duplicate_of_id", type_="foreignkey")
        for col in (
            "coverage_count",
            "qualification_reason",
            "is_qualified",
            "duplicate_reason",
            "duplicate_of_id",
            "is_duplicate",
            "category_confidence",
            "importance_reason",
            "coverage_score",
            "timeliness_score",
            "relevance_score",
            "source_credibility_score",
            "novelty_score",
            "impact_score",
            "importance_level",
            "importance_score",
            "missing_fields_json",
            "quality_status",
            "quality_score",
            "retry_count",
            "extracted_at",
            "extraction_error",
            "extraction_method",
            "image_url",
            "discovered_at",
            "description",
            "publisher",
            "original_url",
        ):
            batch_op.drop_column(col)

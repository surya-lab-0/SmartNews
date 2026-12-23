"""Add continuous monitoring timestamps, retry queue, indexes, and delivery window history.

Revision ID: 0003_continuous_monitoring
Revises: 0002_intelligent_collection
Create Date: 2026-12-22 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_continuous_monitoring"
down_revision: Union[str, Sequence[str], None] = "0002_intelligent_collection"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Use additive ADD COLUMN / CREATE INDEX on SQLite so parent FK cascades never trigger
    op.add_column("articles", sa.Column("updated_at_source", sa.DateTime(timezone=True), nullable=True))
    op.add_column("articles", sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("articles", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "articles",
        sa.Column("is_date_known", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "articles",
        sa.Column("story_update_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("articles", sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "articles",
        sa.Column("is_permanently_blocked", sa.Boolean(), nullable=False, server_default=sa.false()),
    )

    op.execute(
        """
        UPDATE articles
        SET last_checked_at = COALESCE(last_checked_at, fetched_at),
            created_at = COALESCE(created_at, discovered_at, fetched_at),
            is_date_known = CASE WHEN published_at IS NOT NULL THEN TRUE ELSE FALSE END
        """
    )

    with op.batch_alter_table("articles") as batch_op:
        batch_op.alter_column("last_checked_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch_op.alter_column("created_at", existing_type=sa.DateTime(timezone=True), nullable=False)

    op.create_index("ix_articles_extraction_status", "articles", ["extraction_status"])
    op.create_index("ix_articles_next_retry_at", "articles", ["next_retry_at"])

    op.add_column("email_delivery_logs", sa.Column("frequency", sa.String(length=20), nullable=True))
    op.add_column("email_delivery_logs", sa.Column("period_start", sa.DateTime(timezone=True), nullable=True))
    op.add_column("email_delivery_logs", sa.Column("period_end", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "newsletter_logs",
        sa.Column("is_recovered_run", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "newsletter_logs",
        sa.Column("articles_selected", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "newsletter_logs",
        sa.Column("articles_excluded", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    with op.batch_alter_table("newsletter_logs") as batch_op:
        batch_op.drop_column("articles_excluded")
        batch_op.drop_column("articles_selected")
        batch_op.drop_column("is_recovered_run")

    with op.batch_alter_table("email_delivery_logs") as batch_op:
        batch_op.drop_column("period_end")
        batch_op.drop_column("period_start")
        batch_op.drop_column("frequency")

    op.drop_index("ix_articles_next_retry_at", table_name="articles")
    op.drop_index("ix_articles_extraction_status", table_name="articles")

    with op.batch_alter_table("articles") as batch_op:
        batch_op.drop_column("is_permanently_blocked")
        batch_op.drop_column("next_retry_at")
        batch_op.drop_column("story_update_count")
        batch_op.drop_column("is_date_known")
        batch_op.drop_column("created_at")
        batch_op.drop_column("last_checked_at")
        batch_op.drop_column("updated_at_source")

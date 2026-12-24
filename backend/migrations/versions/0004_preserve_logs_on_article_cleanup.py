"""Preserve collection, extraction, and delivery logs when expired articles are cleaned up.

Revision ID: 0004_preserve_logs_on_cleanup
Revises: 0003_continuous_monitoring
Create Date: 2026-12-24 19:35:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_preserve_logs_on_cleanup"
down_revision = "0003_continuous_monitoring"
branch_labels = None
depends_on = None


def _get_article_fk_names(bind, table_name: str) -> list[str]:
    inspector = sa.inspect(bind)
    names: list[str] = []
    for fk in inspector.get_foreign_keys(table_name):
        if fk.get("referred_table") == "articles" and fk.get("name"):
            names.append(fk["name"])
    return names


def upgrade() -> None:
    bind = op.get_bind()

    # 1. email_delivery_logs: allow article_id to become NULL on article retention cleanup
    edl_fks = _get_article_fk_names(bind, "email_delivery_logs")
    with op.batch_alter_table("email_delivery_logs") as batch_op:
        for fk_name in edl_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.alter_column(
            "article_id",
            existing_type=sa.Integer(),
            nullable=True,
        )
        batch_op.create_foreign_key(
            "fk_email_delivery_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 2. extraction_attempt_logs: preserve extraction logs when article is cleaned up
    eal_fks = _get_article_fk_names(bind, "extraction_attempt_logs")
    with op.batch_alter_table("extraction_attempt_logs") as batch_op:
        for fk_name in eal_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_extraction_attempt_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="SET NULL",
        )

    # 3. newsletter_selection_logs: preserve selection logs when article is cleaned up
    nsl_fks = _get_article_fk_names(bind, "newsletter_selection_logs")
    with op.batch_alter_table("newsletter_selection_logs") as batch_op:
        for fk_name in nsl_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_newsletter_selection_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    bind = op.get_bind()

    nsl_fks = _get_article_fk_names(bind, "newsletter_selection_logs")
    with op.batch_alter_table("newsletter_selection_logs") as batch_op:
        for fk_name in nsl_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_newsletter_selection_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="CASCADE",
        )

    eal_fks = _get_article_fk_names(bind, "extraction_attempt_logs")
    with op.batch_alter_table("extraction_attempt_logs") as batch_op:
        for fk_name in eal_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_extraction_attempt_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="CASCADE",
        )

    edl_fks = _get_article_fk_names(bind, "email_delivery_logs")
    with op.batch_alter_table("email_delivery_logs") as batch_op:
        for fk_name in edl_fks:
            batch_op.drop_constraint(fk_name, type_="foreignkey")
        batch_op.create_foreign_key(
            "fk_email_delivery_logs_article_id_articles",
            "articles",
            ["article_id"],
            ["id"],
            ondelete="CASCADE",
        )

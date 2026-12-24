"""Add password reset tokens, admin reauth, audit logs, shared rate limits, and dispatch locks.

Revision ID: 0005_phase1_security_and_reset
Revises: 0004_preserve_logs_on_cleanup
Create Date: 2026-12-24 23:59:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_phase1_security_and_reset"
down_revision = "0004_preserve_logs_on_cleanup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("authentication_sessions") as batch_op:
        batch_op.add_column(
            sa.Column("admin_reauth_at", sa.DateTime(timezone=True), nullable=True)
        )

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subscriber_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["subscriber_id"], ["subscribers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens", ["token_hash"])
    op.create_index("ix_password_reset_tokens_subscriber_id", "password_reset_tokens", ["subscriber_id"])
    op.create_index("ix_password_reset_tokens_expires_at", "password_reset_tokens", ["expires_at"])

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column("admin_email", sa.String(length=254), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target", sa.String(length=255), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="success"),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["admin_id"], ["subscribers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_audit_logs_admin_id", "admin_audit_logs", ["admin_id"])
    op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"])
    op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"])

    op.create_table(
        "rate_limit_hits",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("bucket_key", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_rate_limit_hits_bucket_created",
        "rate_limit_hits",
        ["bucket_key", "created_at"],
    )

    op.create_table(
        "newsletter_dispatch_locks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dispatch_key", sa.String(length=160), nullable=False),
        sa.Column("frequency", sa.String(length=20), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=254), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dispatch_key"),
    )
    op.create_index(
        "ix_newsletter_dispatch_locks_dispatch_key",
        "newsletter_dispatch_locks",
        ["dispatch_key"],
        unique=True,
    )
    op.create_index(
        "ix_newsletter_dispatch_locks_expires_at",
        "newsletter_dispatch_locks",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_table("newsletter_dispatch_locks")
    op.drop_table("rate_limit_hits")
    op.drop_table("admin_audit_logs")
    op.drop_table("password_reset_tokens")
    with op.batch_alter_table("authentication_sessions") as batch_op:
        batch_op.drop_column("admin_reauth_at")

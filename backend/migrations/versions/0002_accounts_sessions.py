"""Add user accounts and hashed browser sessions.

Revision ID: 0002_accounts_sessions
Revises: 0001_initial
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_accounts_sessions"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create normalized user accounts and anonymous/authenticated session records."""
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("display_name", sa.String(length=50), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254",
            name="ck_users_email_normalized",
        ),
        sa.CheckConstraint(
            "display_name = btrim(display_name) AND char_length(display_name) BETWEEN 4 AND 50",
            name="ck_users_display_name_length",
        ),
        sa.CheckConstraint(
            "char_length(password_hash) > 0", name="ck_users_password_hash_nonempty"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("remember_me", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name="ck_user_sessions_token_hash_length"
        ),
        sa.CheckConstraint(
            "idle_expires_at <= absolute_expires_at", name="ck_user_sessions_idle_before_absolute"
        ),
        sa.CheckConstraint(
            "absolute_expires_at > created_at", name="ck_user_sessions_absolute_after_created"
        ),
        sa.CheckConstraint(
            "user_id IS NOT NULL OR remember_me = false",
            name="ck_user_sessions_anonymous_not_remembered",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
    )
    op.create_index(
        "ix_user_sessions_active_by_user",
        "user_sessions",
        ["user_id", "revoked_at"],
        unique=False,
        postgresql_where=sa.text("user_id IS NOT NULL AND revoked_at IS NULL"),
    )


def downgrade() -> None:
    """Remove browser sessions before the account table they reference."""
    op.drop_index("ix_user_sessions_active_by_user", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_table("users")

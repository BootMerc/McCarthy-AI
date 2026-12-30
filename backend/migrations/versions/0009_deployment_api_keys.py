"""Add deployment-scoped API keys and secret-free lifecycle activity."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_deployment_api_keys"
down_revision: str | None = "0008_deployments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Store only peppered key digests and append-only, secret-free lifecycle events."""
    op.create_table(
        "deployment_api_keys",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("deployment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prefix", sa.String(length=16), nullable=False),
        sa.Column("key_digest", sa.LargeBinary(length=32), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rotated_from_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.CheckConstraint("prefix ~ '^[0-9a-f]{16}$'", name="ck_deployment_api_keys_prefix"),
        sa.CheckConstraint(
            "octet_length(key_digest) = 32", name="ck_deployment_api_keys_digest_length"
        ),
        sa.CheckConstraint(
            "label = btrim(label) AND char_length(label) BETWEEN 1 AND 80",
            name="ck_deployment_api_keys_label_length",
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="ck_deployment_api_keys_expiry_after_creation",
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_deployment_api_keys_revocation_after_creation",
        ),
        sa.CheckConstraint(
            "rotated_from_id IS NULL OR rotated_from_id <> id",
            name="ck_deployment_api_keys_not_self_rotated",
        ),
        sa.ForeignKeyConstraint(
            ["deployment_id", "owner_id"],
            ["deployments.id", "deployments.owner_id"],
            name="fk_deployment_api_keys_deployment_owner",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["rotated_from_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_keys_rotated_from_same_deployment",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "deployment_id", "owner_id", name="uq_deployment_api_keys_identity"
        ),
        sa.UniqueConstraint("prefix", name="uq_deployment_api_keys_prefix"),
        sa.UniqueConstraint("rotated_from_id", name="uq_deployment_api_keys_successor"),
    )
    op.create_index(
        "ix_deployment_api_keys_deployment_created",
        "deployment_api_keys",
        ["deployment_id", "owner_id", "created_at"],
    )

    op.create_table(
        "deployment_api_key_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("deployment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("api_key_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("related_api_key_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "event_type IN ('created', 'revoked', 'rotated')",
            name="ck_deployment_api_key_events_type",
        ),
        sa.CheckConstraint(
            "event_type <> 'rotated' OR related_api_key_id IS NOT NULL",
            name="ck_deployment_api_key_events_rotation_target",
        ),
        sa.ForeignKeyConstraint(
            ["api_key_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_key_events_key_identity",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["related_api_key_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_key_events_related_key_identity",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_deployment_api_key_events_deployment_created",
        "deployment_api_key_events",
        ["deployment_id", "owner_id", "created_at"],
    )


def downgrade() -> None:
    """Remove key activity and the deployment API key store."""
    op.drop_index(
        "ix_deployment_api_key_events_deployment_created",
        table_name="deployment_api_key_events",
    )
    op.drop_table("deployment_api_key_events")
    op.drop_index(
        "ix_deployment_api_keys_deployment_created",
        table_name="deployment_api_keys",
    )
    op.drop_table("deployment_api_keys")

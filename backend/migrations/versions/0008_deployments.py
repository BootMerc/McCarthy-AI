"""Add owner-scoped deployments bound to immutable model versions."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_deployments"
down_revision: str | None = "0007_model_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create deployment records and enforce owner-safe version references."""
    op.create_unique_constraint("uq_model_versions_id_owner", "model_versions", ["id", "owner_id"])
    op.create_table(
        "deployments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'inactive'"),
            nullable=False,
        ),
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
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 120",
            name="ck_deployments_name_length",
        ),
        sa.CheckConstraint(
            "status IN ('inactive', 'active', 'failed')",
            name="ck_deployments_status",
        ),
        sa.ForeignKeyConstraint(
            ["model_version_id", "owner_id"],
            ["model_versions.id", "model_versions.owner_id"],
            name="fk_deployments_model_version_owner",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "owner_id", name="uq_deployments_id_owner"),
    )
    op.create_index(
        "ix_deployments_owner_updated",
        "deployments",
        ["owner_id", "updated_at", "id"],
    )
    op.create_index(
        "uq_deployments_owner_name_ci",
        "deployments",
        ["owner_id", sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    """Remove deployment metadata and its model-version composite key."""
    op.drop_index("uq_deployments_owner_name_ci", table_name="deployments")
    op.drop_index("ix_deployments_owner_updated", table_name="deployments")
    op.drop_table("deployments")
    op.drop_constraint("uq_model_versions_id_owner", "model_versions", type_="unique")

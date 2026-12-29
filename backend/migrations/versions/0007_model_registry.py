"""Add owner-scoped model registry entries and immutable version snapshots."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_model_registry"
down_revision: str | None = "0006_training_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create owner-bound registry tables and enforce version immutability in PostgreSQL."""
    op.create_unique_constraint("uq_training_jobs_id_owner", "training_jobs", ["id", "owner_id"])

    op.create_table(
        "models",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=True),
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
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 120",
            name="ck_models_name_length",
        ),
        sa.CheckConstraint(
            "description IS NULL OR char_length(description) <= 2000",
            name="ck_models_description_length",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_models_owner_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "owner_id", name="uq_models_id_owner"),
    )
    op.create_index("ix_models_owner_updated", "models", ["owner_id", "updated_at", "id"])
    op.create_index(
        "uq_models_owner_name_ci",
        "models",
        ["owner_id", sa.text("lower(name)")],
        unique=True,
    )

    op.create_table(
        "model_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("model_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_training_job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_name", sa.String(length=255), nullable=False),
        sa.Column("dataset_version_number", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(length=20), nullable=False),
        sa.Column("algorithm_id", sa.String(length=64), nullable=False),
        sa.Column("matrix_format", sa.String(length=10), nullable=False),
        sa.Column("algorithm_parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("experiment_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("evaluation_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("artifact_storage_key", sa.String(length=512), nullable=False),
        sa.Column("artifact_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=False),
        sa.Column("manifest_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("manifest_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version_number > 0", name="ck_model_versions_number_positive"),
        sa.CheckConstraint(
            "task_type IN ('classification', 'regression')", name="ck_model_versions_task_type"
        ),
        sa.CheckConstraint(
            "matrix_format IN ('dense', 'sparse')", name="ck_model_versions_matrix_format"
        ),
        sa.CheckConstraint(
            "artifact_size_bytes > 0", name="ck_model_versions_artifact_size_positive"
        ),
        sa.CheckConstraint(
            "manifest_size_bytes > 0", name="ck_model_versions_manifest_size_positive"
        ),
        sa.CheckConstraint(
            "artifact_sha256 ~ '^[0-9a-f]{64}$'", name="ck_model_versions_artifact_sha256"
        ),
        sa.ForeignKeyConstraint(
            ["model_id", "owner_id"],
            ["models.id", "models.owner_id"],
            name="fk_model_versions_model_owner",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["source_training_job_id", "owner_id"],
            ["training_jobs.id", "training_jobs.owner_id"],
            name="fk_model_versions_source_run_owner",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_id", "version_number", name="uq_model_versions_number"),
        sa.UniqueConstraint(
            "model_id", "source_training_job_id", name="uq_model_versions_source_run"
        ),
        sa.UniqueConstraint("artifact_storage_key", name="uq_model_versions_storage_key"),
    )
    op.create_index(
        "ix_model_versions_model_history", "model_versions", ["model_id", "version_number"]
    )
    op.create_index("ix_model_versions_owner_created", "model_versions", ["owner_id", "created_at"])
    op.execute(
        "CREATE FUNCTION reject_model_version_update() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN "
        "RAISE EXCEPTION 'model version metadata is immutable' USING ERRCODE = '55000'; "
        "END; $$"
    )
    op.execute(
        "CREATE TRIGGER trg_model_versions_immutable BEFORE UPDATE ON model_versions "
        "FOR EACH ROW EXECUTE FUNCTION reject_model_version_update()"
    )


def downgrade() -> None:
    """Remove the registry schema and its immutable-version guard."""
    op.execute("DROP TRIGGER IF EXISTS trg_model_versions_immutable ON model_versions")
    op.execute("DROP FUNCTION IF EXISTS reject_model_version_update()")
    op.drop_index("ix_model_versions_owner_created", table_name="model_versions")
    op.drop_index("ix_model_versions_model_history", table_name="model_versions")
    op.drop_table("model_versions")
    op.drop_index("uq_models_owner_name_ci", table_name="models")
    op.drop_index("ix_models_owner_updated", table_name="models")
    op.drop_table("models")
    op.drop_constraint("uq_training_jobs_id_owner", "training_jobs", type_="unique")

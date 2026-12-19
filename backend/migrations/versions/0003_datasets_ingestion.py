"""Add datasets, immutable versions, ingestion jobs and storage-deletion journal.

Revision ID: 0003_datasets_ingestion
Revises: 0002_accounts_sessions
Create Date: 2026-12-19
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_datasets_ingestion"
down_revision: str | None = "0002_accounts_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the Phase 3 dataset domain and durable lifecycle records."""
    op.create_table(
        "datasets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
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
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 255",
            name="ck_datasets_name_length",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_datasets_owner_id_users", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_datasets_owner_created", "datasets", ["owner_id", "created_at"])

    op.create_table(
        "dataset_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("source_format", sa.String(length=4), nullable=False),
        sa.Column("declared_content_type", sa.String(length=255), nullable=True),
        sa.Column("raw_storage_key", sa.String(length=512), nullable=False),
        sa.Column("raw_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("raw_sha256", sa.String(length=64), nullable=False),
        sa.Column("parquet_storage_key", sa.String(length=512), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'queued'"), nullable=False
        ),
        sa.Column("row_count", sa.BigInteger(), nullable=True),
        sa.Column("column_count", sa.Integer(), nullable=True),
        sa.Column("profile", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("version_number > 0", name="ck_dataset_versions_number_positive"),
        sa.CheckConstraint(
            "char_length(btrim(original_filename)) BETWEEN 1 AND 255",
            name="ck_dataset_versions_original_filename",
        ),
        sa.CheckConstraint(
            "source_format IN ('csv', 'xlsx', 'xls')", name="ck_dataset_versions_source_format"
        ),
        sa.CheckConstraint("raw_size_bytes > 0", name="ck_dataset_versions_raw_size_positive"),
        sa.CheckConstraint("raw_sha256 ~ '^[0-9a-f]{64}$'", name="ck_dataset_versions_raw_sha256"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed')",
            name="ck_dataset_versions_status",
        ),
        sa.CheckConstraint(
            "row_count IS NULL OR row_count >= 0", name="ck_dataset_versions_row_count"
        ),
        sa.CheckConstraint(
            "column_count IS NULL OR column_count >= 0", name="ck_dataset_versions_column_count"
        ),
        sa.CheckConstraint(
            "status <> 'ready' OR (parquet_storage_key IS NOT NULL AND row_count IS NOT NULL "
            "AND column_count IS NOT NULL AND profile IS NOT NULL AND completed_at IS NOT NULL)",
            name="ck_dataset_versions_ready_complete",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name="fk_dataset_versions_dataset_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", "version_number", name="uq_dataset_versions_number"),
        sa.UniqueConstraint("raw_storage_key", name="uq_dataset_versions_raw_storage_key"),
        sa.UniqueConstraint("parquet_storage_key", name="uq_dataset_versions_parquet_storage_key"),
    )
    op.create_index(
        "ix_dataset_versions_dataset_created", "dataset_versions", ["dataset_id", "created_at"]
    )

    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'queued'"), nullable=False
        ),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("celery_task_id", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_ingestion_jobs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_ingestion_jobs_attempt_count"),
        sa.CheckConstraint(
            "status <> 'running' OR (started_at IS NOT NULL AND heartbeat_at IS NOT NULL)",
            name="ck_ingestion_jobs_running_timestamps",
        ),
        sa.CheckConstraint(
            "status NOT IN ('succeeded', 'failed') OR completed_at IS NOT NULL",
            name="ck_ingestion_jobs_completed_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_version_id"],
            ["dataset_versions.id"],
            name="fk_ingestion_jobs_dataset_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_version_id", name="uq_ingestion_jobs_dataset_version"),
    )
    op.create_index("ix_ingestion_jobs_queue", "ingestion_jobs", ["status", "created_at"])
    op.create_index(
        "ix_ingestion_jobs_running_heartbeat",
        "ingestion_jobs",
        ["heartbeat_at"],
        postgresql_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "storage_deletions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("file_kind", sa.String(length=32), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default=sa.text("'pending'"), nullable=False
        ),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "file_kind IN ('raw_upload', 'parquet_snapshot', 'model_artifact')",
            name="ck_storage_deletions_file_kind",
        ),
        sa.CheckConstraint(
            "source_type IN ('dataset_version', 'model_version')",
            name="ck_storage_deletions_source_type",
        ),
        sa.CheckConstraint(
            "char_length(btrim(storage_key)) > 0", name="ck_storage_deletions_storage_key"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'done')", name="ck_storage_deletions_status"
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_storage_deletions_attempt_count"),
        sa.CheckConstraint(
            "status <> 'done' OR completed_at IS NOT NULL",
            name="ck_storage_deletions_done_timestamp",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key", name="uq_storage_deletions_storage_key"),
    )
    op.create_index("ix_storage_deletions_due", "storage_deletions", ["status", "next_attempt_at"])


def downgrade() -> None:
    """Drop dataset lifecycle tables in reverse dependency order."""
    op.drop_index("ix_storage_deletions_due", table_name="storage_deletions")
    op.drop_table("storage_deletions")
    op.drop_index("ix_ingestion_jobs_running_heartbeat", table_name="ingestion_jobs")
    op.drop_index("ix_ingestion_jobs_queue", table_name="ingestion_jobs")
    op.drop_table("ingestion_jobs")
    op.drop_index("ix_dataset_versions_dataset_created", table_name="dataset_versions")
    op.drop_table("dataset_versions")
    op.drop_index("ix_datasets_owner_created", table_name="datasets")
    op.drop_table("datasets")

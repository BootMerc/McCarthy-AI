"""Add durable, owner-scoped training submissions and their dispatch outbox."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_training_jobs"
down_revision: str | None = "0004_ingestion_dispatch"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Persist validated training inputs before any broker publication."""
    op.create_table(
        "training_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dataset_version_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'queued'"), nullable=False
        ),
        sa.Column("task_type", sa.String(length=20), nullable=False),
        sa.Column("algorithm_id", sa.String(length=64), nullable=False),
        sa.Column("algorithm_parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("experiment_config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("matrix_format", sa.String(length=10), nullable=False),
        sa.Column("memory_estimate_bytes", sa.BigInteger(), nullable=False),
        sa.Column("memory_budget_bytes", sa.BigInteger(), nullable=False),
        sa.Column("train_rows", sa.BigInteger(), nullable=False),
        sa.Column("generated_feature_count", sa.Integer(), nullable=False),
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
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_training_jobs_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_training_jobs_attempt_count"),
        sa.CheckConstraint(
            "memory_estimate_bytes > 0 AND memory_budget_bytes > 0 "
            "AND memory_estimate_bytes <= memory_budget_bytes",
            name="ck_training_jobs_memory_positive",
        ),
        sa.CheckConstraint(
            "task_type IN ('classification', 'regression')", name="ck_training_jobs_task_type"
        ),
        sa.CheckConstraint(
            "matrix_format IN ('dense', 'sparse')", name="ck_training_jobs_matrix_format"
        ),
        sa.CheckConstraint("train_rows > 0", name="ck_training_jobs_train_rows_positive"),
        sa.CheckConstraint(
            "generated_feature_count > 0", name="ck_training_jobs_feature_count_positive"
        ),
        sa.CheckConstraint(
            "status <> 'running' OR (started_at IS NOT NULL AND heartbeat_at IS NOT NULL)",
            name="ck_training_jobs_running_timestamps",
        ),
        sa.CheckConstraint(
            "status NOT IN ('succeeded', 'failed', 'cancelled') OR completed_at IS NOT NULL",
            name="ck_training_jobs_completed_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_training_jobs_owner_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["dataset_version_id"],
            ["dataset_versions.id"],
            name="fk_training_jobs_dataset_version_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_training_jobs_owner_queue", "training_jobs", ["owner_id", "status", "created_at"]
    )
    op.create_index(
        "ix_training_jobs_dispatch",
        "training_jobs",
        ["status", "next_attempt_at", "last_dispatched_at"],
    )
    op.create_index(
        "ix_training_jobs_running_heartbeat",
        "training_jobs",
        ["heartbeat_at"],
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    """Drop the training-job domain without touching datasets or existing jobs."""
    op.drop_index("ix_training_jobs_running_heartbeat", table_name="training_jobs")
    op.drop_index("ix_training_jobs_dispatch", table_name="training_jobs")
    op.drop_index("ix_training_jobs_owner_queue", table_name="training_jobs")
    op.drop_table("training_jobs")

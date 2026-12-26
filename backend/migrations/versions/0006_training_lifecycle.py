"""Add training execution stages, cancellation, results and cursor logs."""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_training_lifecycle"
down_revision: str | None = "0005_training_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Persist worker stages, safe cancellation requests, results and model artifact metadata."""
    op.add_column(
        "training_jobs",
        sa.Column(
            "stage", sa.String(length=32), server_default=sa.text("'queued'"), nullable=False
        ),
    )
    op.add_column(
        "training_jobs",
        sa.Column(
            "cancel_requested", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "training_jobs",
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column("training_jobs", sa.Column("artifact_storage_key", sa.String(length=512)))
    op.add_column("training_jobs", sa.Column("artifact_size_bytes", sa.BigInteger()))
    op.create_check_constraint(
        "ck_training_jobs_stage",
        "training_jobs",
        "stage IN ('queued', 'loading', 'preparing', 'fitting', 'evaluating', 'saving', "
        "'completed', 'failed', 'cancelled')",
    )
    op.create_check_constraint(
        "ck_training_jobs_artifact_metadata",
        "training_jobs",
        "(artifact_storage_key IS NULL AND artifact_size_bytes IS NULL) OR "
        "(artifact_storage_key IS NOT NULL AND artifact_size_bytes > 0)",
    )

    op.create_table(
        "training_job_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("message", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(message) BETWEEN 1 AND 255", name="ck_training_job_logs_message"
        ),
        sa.CheckConstraint(
            "stage IN ('queued', 'loading', 'preparing', 'fitting', 'evaluating', 'saving', "
            "'completed', 'failed', 'cancelled')",
            name="ck_training_job_logs_stage",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["training_jobs.id"], name="fk_training_job_logs_job_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_training_job_logs_job_cursor", "training_job_logs", ["job_id", "id"])
    op.drop_constraint("ck_storage_deletions_source_type", "storage_deletions", type_="check")
    op.create_check_constraint(
        "ck_storage_deletions_source_type",
        "storage_deletions",
        "source_type IN ('dataset_version', 'model_version', 'training_job')",
    )


def downgrade() -> None:
    """Remove training execution metadata and append-only logs."""
    op.drop_constraint("ck_storage_deletions_source_type", "storage_deletions", type_="check")
    # Preserve pending artifact purge records through a rollback. The journal has no source FK,
    # and "model_version" is the pre-training generic model-artifact source type.
    op.execute(
        "UPDATE storage_deletions SET source_type = 'model_version' "
        "WHERE source_type = 'training_job'"
    )
    op.create_check_constraint(
        "ck_storage_deletions_source_type",
        "storage_deletions",
        "source_type IN ('dataset_version', 'model_version')",
    )
    op.drop_index("ix_training_job_logs_job_cursor", table_name="training_job_logs")
    op.drop_table("training_job_logs")
    op.drop_constraint("ck_training_jobs_artifact_metadata", "training_jobs", type_="check")
    op.drop_constraint("ck_training_jobs_stage", "training_jobs", type_="check")
    op.drop_column("training_jobs", "artifact_size_bytes")
    op.drop_column("training_jobs", "artifact_storage_key")
    op.drop_column("training_jobs", "result")
    op.drop_column("training_jobs", "cancel_requested")
    op.drop_column("training_jobs", "stage")

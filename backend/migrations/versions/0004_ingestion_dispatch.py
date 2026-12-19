"""Add durable dispatch and retry scheduling to ingestion jobs.

Revision ID: 0004_ingestion_dispatch
Revises: 0003_datasets_ingestion
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_ingestion_dispatch"
down_revision: str | None = "0003_datasets_ingestion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add a retry due time and a publication cooldown to each durable job."""
    op.add_column(
        "ingestion_jobs",
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "dataset_versions",
        sa.Column("parquet_size_bytes", sa.BigInteger(), nullable=True),
    )
    op.create_check_constraint(
        "ck_dataset_versions_parquet_size_positive",
        "dataset_versions",
        "parquet_size_bytes IS NULL OR parquet_size_bytes > 0",
    )
    op.add_column(
        "ingestion_jobs",
        sa.Column("last_dispatched_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_ingestion_jobs_dispatch",
        "ingestion_jobs",
        ["status", "next_attempt_at", "last_dispatched_at"],
    )


def downgrade() -> None:
    """Remove only the dispatch scheduling fields and index."""
    op.drop_index("ix_ingestion_jobs_dispatch", table_name="ingestion_jobs")
    op.drop_column("ingestion_jobs", "last_dispatched_at")
    op.drop_column("ingestion_jobs", "next_attempt_at")
    op.drop_constraint(
        "ck_dataset_versions_parquet_size_positive", "dataset_versions", type_="check"
    )
    op.drop_column("dataset_versions", "parquet_size_bytes")

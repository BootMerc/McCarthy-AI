"""Dataset, immutable version, ingestion-job and storage-deletion records."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from mccarthy_api.core.database import Base


class Dataset(Base):
    """A user-owned logical dataset that can have multiple immutable versions."""

    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 255",
            name="ck_datasets_name_length",
        ),
        ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_datasets_owner_id_users", ondelete="CASCADE"
        ),
        Index("ix_datasets_owner_created", "owner_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class DatasetVersion(Base):
    """An immutable source upload and its derived processing metadata."""

    __tablename__ = "dataset_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_dataset_versions_number_positive"),
        CheckConstraint(
            "char_length(btrim(original_filename)) BETWEEN 1 AND 255",
            name="ck_dataset_versions_original_filename",
        ),
        CheckConstraint(
            "source_format IN ('csv', 'xlsx', 'xls')", name="ck_dataset_versions_source_format"
        ),
        CheckConstraint("raw_size_bytes > 0", name="ck_dataset_versions_raw_size_positive"),
        CheckConstraint("raw_sha256 ~ '^[0-9a-f]{64}$'", name="ck_dataset_versions_raw_sha256"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed')",
            name="ck_dataset_versions_status",
        ),
        CheckConstraint(
            "row_count IS NULL OR row_count >= 0", name="ck_dataset_versions_row_count"
        ),
        CheckConstraint(
            "column_count IS NULL OR column_count >= 0", name="ck_dataset_versions_column_count"
        ),
        CheckConstraint(
            "parquet_size_bytes IS NULL OR parquet_size_bytes > 0",
            name="ck_dataset_versions_parquet_size_positive",
        ),
        CheckConstraint(
            "status <> 'ready' OR (parquet_storage_key IS NOT NULL AND parquet_size_bytes IS NOT NULL "
            "AND row_count IS NOT NULL "
            "AND column_count IS NOT NULL AND profile IS NOT NULL AND completed_at IS NOT NULL)",
            name="ck_dataset_versions_ready_complete",
        ),
        ForeignKeyConstraint(
            ["dataset_id"],
            ["datasets.id"],
            name="fk_dataset_versions_dataset_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint("dataset_id", "version_number", name="uq_dataset_versions_number"),
        UniqueConstraint("raw_storage_key", name="uq_dataset_versions_raw_storage_key"),
        UniqueConstraint("parquet_storage_key", name="uq_dataset_versions_parquet_storage_key"),
        Index("ix_dataset_versions_dataset_created", "dataset_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    dataset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_format: Mapped[str] = mapped_column(String(4), nullable=False)
    declared_content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    raw_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    parquet_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    parquet_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default=text("'queued'")
    )
    row_count: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    column_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    profile: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IngestionJob(Base):
    """Durable PostgreSQL state for one dataset-version ingestion attempt lifecycle."""

    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_ingestion_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_ingestion_jobs_attempt_count"),
        CheckConstraint(
            "status <> 'running' OR (started_at IS NOT NULL AND heartbeat_at IS NOT NULL)",
            name="ck_ingestion_jobs_running_timestamps",
        ),
        CheckConstraint(
            "status NOT IN ('succeeded', 'failed') OR completed_at IS NOT NULL",
            name="ck_ingestion_jobs_completed_timestamp",
        ),
        ForeignKeyConstraint(
            ["dataset_version_id"],
            ["dataset_versions.id"],
            name="fk_ingestion_jobs_dataset_version_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint("dataset_version_id", name="uq_ingestion_jobs_dataset_version"),
        Index("ix_ingestion_jobs_queue", "status", "created_at"),
        Index(
            "ix_ingestion_jobs_dispatch",
            "status",
            "next_attempt_at",
            "last_dispatched_at",
        ),
        Index(
            "ix_ingestion_jobs_running_heartbeat",
            "heartbeat_at",
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    dataset_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default=text("'queued'")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrainingJob(Base):
    """Durable owner-scoped training request and PostgreSQL dispatch-outbox record."""

    __tablename__ = "training_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_training_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_training_jobs_attempt_count"),
        CheckConstraint(
            "memory_estimate_bytes > 0 AND memory_budget_bytes > 0 "
            "AND memory_estimate_bytes <= memory_budget_bytes",
            name="ck_training_jobs_memory_positive",
        ),
        CheckConstraint(
            "task_type IN ('classification', 'regression')",
            name="ck_training_jobs_task_type",
        ),
        CheckConstraint(
            "matrix_format IN ('dense', 'sparse')",
            name="ck_training_jobs_matrix_format",
        ),
        CheckConstraint("train_rows > 0", name="ck_training_jobs_train_rows_positive"),
        CheckConstraint(
            "generated_feature_count > 0", name="ck_training_jobs_feature_count_positive"
        ),
        CheckConstraint(
            "status <> 'running' OR (started_at IS NOT NULL AND heartbeat_at IS NOT NULL)",
            name="ck_training_jobs_running_timestamps",
        ),
        CheckConstraint(
            "status NOT IN ('succeeded', 'failed', 'cancelled') OR completed_at IS NOT NULL",
            name="ck_training_jobs_completed_timestamp",
        ),
        CheckConstraint(
            "stage IN ('queued', 'loading', 'preparing', 'fitting', 'evaluating', 'saving', "
            "'completed', 'failed', 'cancelled')",
            name="ck_training_jobs_stage",
        ),
        CheckConstraint(
            "(artifact_storage_key IS NULL AND artifact_size_bytes IS NULL) OR "
            "(artifact_storage_key IS NOT NULL AND artifact_size_bytes > 0)",
            name="ck_training_jobs_artifact_metadata",
        ),
        ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_training_jobs_owner_id_users", ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["dataset_version_id"],
            ["dataset_versions.id"],
            name="fk_training_jobs_dataset_version_id",
            ondelete="CASCADE",
        ),
        UniqueConstraint("id", "owner_id", name="uq_training_jobs_id_owner"),
        Index("ix_training_jobs_owner_queue", "owner_id", "status", "created_at"),
        Index(
            "ix_training_jobs_dispatch",
            "status",
            "next_attempt_at",
            "last_dispatched_at",
        ),
        Index(
            "ix_training_jobs_running_heartbeat",
            "heartbeat_at",
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dataset_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="queued", server_default=text("'queued'")
    )
    stage: Mapped[str] = mapped_column(
        String(32), nullable=False, default="queued", server_default=text("'queued'")
    )
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    task_type: Mapped[str] = mapped_column(String(20), nullable=False)
    algorithm_id: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm_parameters: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    experiment_config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    matrix_format: Mapped[str] = mapped_column(String(10), nullable=False)
    memory_estimate_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    memory_budget_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    train_rows: Mapped[int] = mapped_column(BigInteger, nullable=False)
    generated_feature_count: Mapped[int] = mapped_column(Integer, nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    artifact_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    artifact_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrainingJobLog(Base):
    """Append-only, cursor-addressable lifecycle events for one training job."""

    __tablename__ = "training_job_logs"
    __table_args__ = (
        CheckConstraint(
            "char_length(message) BETWEEN 1 AND 255", name="ck_training_job_logs_message"
        ),
        CheckConstraint(
            "stage IN ('queued', 'loading', 'preparing', 'fitting', 'evaluating', 'saving', "
            "'completed', 'failed', 'cancelled')",
            name="ck_training_job_logs_stage",
        ),
        ForeignKeyConstraint(
            ["job_id"],
            ["training_jobs.id"],
            name="fk_training_job_logs_job_id",
            ondelete="CASCADE",
        ),
        Index("ix_training_job_logs_job_cursor", "job_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    job_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StorageDeletion(Base):
    """Retryable file-deletion journal; intentionally has no resource foreign key."""

    __tablename__ = "storage_deletions"
    __table_args__ = (
        CheckConstraint(
            "file_kind IN ('raw_upload', 'parquet_snapshot', 'model_artifact')",
            name="ck_storage_deletions_file_kind",
        ),
        CheckConstraint(
            "source_type IN ('dataset_version', 'model_version', 'training_job')",
            name="ck_storage_deletions_source_type",
        ),
        CheckConstraint(
            "char_length(btrim(storage_key)) > 0", name="ck_storage_deletions_storage_key"
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'done')", name="ck_storage_deletions_status"
        ),
        CheckConstraint("attempt_count >= 0", name="ck_storage_deletions_attempt_count"),
        CheckConstraint(
            "status <> 'done' OR completed_at IS NOT NULL",
            name="ck_storage_deletions_done_timestamp",
        ),
        UniqueConstraint("storage_key", name="uq_storage_deletions_storage_key"),
        Index("ix_storage_deletions_due", "status", "next_attempt_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default=text("'pending'")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

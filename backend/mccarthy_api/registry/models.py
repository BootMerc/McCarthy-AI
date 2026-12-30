"""Owner-scoped model registry entries and immutable model-version snapshots."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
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


class Model(Base):
    """A user's logical model, which may temporarily have no registered versions."""

    __tablename__ = "models"
    __table_args__ = (
        CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 120",
            name="ck_models_name_length",
        ),
        CheckConstraint(
            "description IS NULL OR char_length(description) <= 2000",
            name="ck_models_description_length",
        ),
        ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name="fk_models_owner_id_users", ondelete="CASCADE"
        ),
        UniqueConstraint("id", "owner_id", name="uq_models_id_owner"),
        Index("ix_models_owner_updated", "owner_id", "updated_at", "id"),
        Index("uq_models_owner_name_ci", "owner_id", text("lower(name)"), unique=True),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ModelVersion(Base):
    """An immutable, owner-bound snapshot of a verified training run and artifact copy."""

    __tablename__ = "model_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_model_versions_number_positive"),
        CheckConstraint(
            "task_type IN ('classification', 'regression')", name="ck_model_versions_task_type"
        ),
        CheckConstraint(
            "matrix_format IN ('dense', 'sparse')", name="ck_model_versions_matrix_format"
        ),
        CheckConstraint("artifact_size_bytes > 0", name="ck_model_versions_artifact_size_positive"),
        CheckConstraint("manifest_size_bytes > 0", name="ck_model_versions_manifest_size_positive"),
        CheckConstraint(
            "artifact_sha256 ~ '^[0-9a-f]{64}$'", name="ck_model_versions_artifact_sha256"
        ),
        ForeignKeyConstraint(
            ["model_id", "owner_id"],
            ["models.id", "models.owner_id"],
            name="fk_model_versions_model_owner",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["source_training_job_id", "owner_id"],
            ["training_jobs.id", "training_jobs.owner_id"],
            name="fk_model_versions_source_run_owner",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("model_id", "version_number", name="uq_model_versions_number"),
        UniqueConstraint("model_id", "source_training_job_id", name="uq_model_versions_source_run"),
        UniqueConstraint("artifact_storage_key", name="uq_model_versions_storage_key"),
        UniqueConstraint("id", "owner_id", name="uq_model_versions_id_owner"),
        Index("ix_model_versions_model_history", "model_id", "version_number"),
        Index("ix_model_versions_owner_created", "owner_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    model_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_training_job_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dataset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dataset_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    dataset_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    task_type: Mapped[str] = mapped_column(String(20), nullable=False)
    algorithm_id: Mapped[str] = mapped_column(String(64), nullable=False)
    matrix_format: Mapped[str] = mapped_column(String(10), nullable=False)
    algorithm_parameters: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    experiment_config: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    evaluation_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    artifact_storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    artifact_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    manifest_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    manifest_metadata: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

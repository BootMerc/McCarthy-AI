"""Shared owner-wide accounting for every persisted private-storage artifact."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob
from mccarthy_api.registry.models import ModelVersion


def owner_storage_usage_bytes(db: Session, owner_id: UUID) -> int:
    """Return charged bytes for source files, training artifacts and registry copies."""
    dataset_bytes = db.scalar(
        select(
            func.coalesce(
                func.sum(
                    DatasetVersion.raw_size_bytes
                    + func.coalesce(DatasetVersion.parquet_size_bytes, 0)
                ),
                0,
            )
        )
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(Dataset.owner_id == owner_id)
    )
    training_artifact_bytes = db.scalar(
        select(func.coalesce(func.sum(TrainingJob.artifact_size_bytes), 0)).where(
            TrainingJob.owner_id == owner_id,
            TrainingJob.artifact_storage_key.is_not(None),
        )
    )
    model_version_bytes = db.scalar(
        select(
            func.coalesce(
                func.sum(ModelVersion.artifact_size_bytes + ModelVersion.manifest_size_bytes),
                0,
            )
        ).where(ModelVersion.owner_id == owner_id)
    )
    return (
        int(dataset_bytes or 0) + int(training_artifact_bytes or 0) + int(model_version_bytes or 0)
    )

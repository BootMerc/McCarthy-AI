"""Shared, idempotent storage journaling for confirmed resource cascades."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from mccarthy_api.datasets.models import DatasetVersion, StorageDeletion, TrainingJob
from mccarthy_api.deployments.models import Deployment
from mccarthy_api.registry.models import Model, ModelVersion


@dataclass(frozen=True, slots=True)
class StorageFile:
    storage_key: str
    file_kind: str
    source_type: str
    source_id: UUID
    size_bytes: int


def dataset_file_specs(
    versions: list[DatasetVersion],
    training_jobs: list[TrainingJob],
    model_versions: list[ModelVersion],
) -> list[StorageFile]:
    """Return the canonical raw, snapshot, training and registered artifact file set."""
    files: list[StorageFile] = []
    for dataset_version in versions:
        files.append(
            StorageFile(
                dataset_version.raw_storage_key,
                "raw_upload",
                "dataset_version",
                dataset_version.id,
                dataset_version.raw_size_bytes,
            )
        )
        if dataset_version.parquet_storage_key:
            files.append(
                StorageFile(
                    dataset_version.parquet_storage_key,
                    "parquet_snapshot",
                    "dataset_version",
                    dataset_version.id,
                    dataset_version.parquet_size_bytes or 0,
                )
            )
    for job in training_jobs:
        if job.artifact_storage_key:
            # TrainingJob.artifact_size_bytes already accounts for artifact + sidecar manifest.
            artifact_size = job.artifact_size_bytes or 0
            files.extend(
                (
                    StorageFile(
                        job.artifact_storage_key,
                        "model_artifact",
                        "training_job",
                        job.id,
                        artifact_size,
                    ),
                    StorageFile(
                        f"{job.artifact_storage_key}.manifest.json",
                        "model_artifact",
                        "training_job",
                        job.id,
                        0,
                    ),
                )
            )
    for model_version in model_versions:
        files.extend(model_version_file_specs(model_version))
    return canonical_storage_files(files)


def model_version_file_specs(version: ModelVersion) -> list[StorageFile]:
    """Return a registered version's independently stored artifact and manifest."""
    return [
        StorageFile(
            version.artifact_storage_key,
            "model_artifact",
            "model_version",
            version.id,
            version.artifact_size_bytes,
        ),
        StorageFile(
            f"{version.artifact_storage_key}.manifest.json",
            "model_artifact",
            "model_version",
            version.id,
            version.manifest_size_bytes,
        ),
    ]


def deployment_deletion_impacts(
    db: Session, *, owner_id: UUID, model_versions: list[ModelVersion]
) -> list[dict[str, object]]:
    """Return safe metadata for deployments that cascade with the selected model versions."""
    version_ids = sorted({version.id for version in model_versions}, key=str)
    if not version_ids:
        return []
    rows = db.execute(
        select(Deployment, ModelVersion, Model)
        .join(
            ModelVersion,
            (Deployment.model_version_id == ModelVersion.id)
            & (Deployment.owner_id == ModelVersion.owner_id),
        )
        .join(
            Model,
            (ModelVersion.model_id == Model.id) & (ModelVersion.owner_id == Model.owner_id),
        )
        .where(Deployment.owner_id == owner_id, Deployment.model_version_id.in_(version_ids))
        .order_by(Deployment.name, Deployment.id)
    ).all()
    return [
        {
            "id": deployment.id,
            "name": deployment.name,
            "status": deployment.status,
            "model_version_id": version.id,
            "model_name": model.name,
            "version_number": version.version_number,
            "will_be_deleted": True,
        }
        for deployment, version, model in rows
    ]


def training_job_file_specs(jobs: list[TrainingJob]) -> list[StorageFile]:
    """Return training artifact and sidecar files for one or more experiment runs."""
    files: list[StorageFile] = []
    for job in jobs:
        if not job.artifact_storage_key:
            continue
        files.extend(
            (
                StorageFile(
                    job.artifact_storage_key,
                    "model_artifact",
                    "training_job",
                    job.id,
                    job.artifact_size_bytes or 0,
                ),
                StorageFile(
                    f"{job.artifact_storage_key}.manifest.json",
                    "model_artifact",
                    "training_job",
                    job.id,
                    0,
                ),
            )
        )
    return canonical_storage_files(files)


def canonical_storage_files(files: list[StorageFile]) -> list[StorageFile]:
    """Deduplicate file keys deterministically and reject ambiguous ownership metadata."""
    by_key: dict[str, StorageFile] = {}
    for item in files:
        existing = by_key.get(item.storage_key)
        if existing is None:
            by_key[item.storage_key] = item
            continue
        if (
            existing.file_kind != item.file_kind
            or existing.source_type != item.source_type
            or existing.source_id != item.source_id
        ):
            raise ValueError("A storage key is assigned to multiple deletion resources.")
        if existing.size_bytes != item.size_bytes:
            by_key[item.storage_key] = StorageFile(
                existing.storage_key,
                existing.file_kind,
                existing.source_type,
                existing.source_id,
                max(existing.size_bytes, item.size_bytes),
            )
    return [by_key[key] for key in sorted(by_key)]


def storage_impact(files: list[StorageFile]) -> tuple[list[dict[str, object]], int, int]:
    """Summarize the exact deduplicated file set by public kind, count and bytes."""
    canonical = canonical_storage_files(files)
    totals: dict[str, tuple[int, int]] = {}
    for item in canonical:
        count, byte_count = totals.get(item.file_kind, (0, 0))
        totals[item.file_kind] = (count + 1, byte_count + item.size_bytes)
    ordered_kinds = ("raw_upload", "parquet_snapshot", "model_artifact")
    summary: list[dict[str, object]] = [
        {
            "kind": kind,
            "file_count": totals.get(kind, (0, 0))[0],
            "total_bytes": totals.get(kind, (0, 0))[1],
        }
        for kind in ordered_kinds
    ]
    return summary, len(canonical), sum(item.size_bytes for item in canonical)


def journal_storage_files(db: Session, files: list[StorageFile]) -> int:
    """Upsert pending purge rows in the same transaction as resource deletion."""
    canonical = canonical_storage_files(files)
    if not canonical:
        return 0
    keys = [item.storage_key for item in canonical]
    existing = list(
        db.scalars(
            select(StorageDeletion)
            .where(StorageDeletion.storage_key.in_(keys))
            .order_by(StorageDeletion.storage_key)
            .with_for_update()
        )
    )
    existing_by_key = {entry.storage_key: entry for entry in existing}
    now = datetime.now(UTC)
    for item in canonical:
        entry = existing_by_key.get(item.storage_key)
        if entry is None:
            db.add(
                StorageDeletion(
                    storage_key=item.storage_key,
                    file_kind=item.file_kind,
                    source_type=item.source_type,
                    source_id=item.source_id,
                    status="pending",
                    next_attempt_at=now,
                )
            )
            continue
        entry.file_kind = item.file_kind
        entry.source_type = item.source_type
        entry.source_id = item.source_id
        entry.status = "pending"
        entry.next_attempt_at = now
        entry.last_error_code = None
        entry.completed_at = None
    return len(canonical)


def invalidate_model_versions(_db: Session, *, _owner_id: UUID, _version_ids: list[UUID]) -> None:
    """Phase 7 cache-eviction seam; no inference cache exists in Phase 6."""
    return None

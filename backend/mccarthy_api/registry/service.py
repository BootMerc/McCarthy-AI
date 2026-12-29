"""Transactional model registration with owner-wide quota and safe artifact publication."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.core.settings import Settings
from mccarthy_api.core.storage_accounting import owner_storage_usage_bytes
from mccarthy_api.datasets.models import Dataset, DatasetVersion, StorageDeletion, TrainingJob
from mccarthy_api.datasets.storage import (
    MEBIBYTE,
    StorageQuotaExceeded,
    StorageSpaceLow,
    StorageUnavailable,
    remove_storage_key,
    resolve_storage_path,
)
from mccarthy_api.registry.models import Model, ModelVersion
from mccarthy_api.registry.storage import publish_model_version_artifact
from mccarthy_ml.artifacts import ModelArtifactError


class RegistryError(Exception):
    """Stable domain failure safe to return from a registry endpoint."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _normalise_name(value: str) -> str:
    name = value.strip()
    if not 1 <= len(name) <= 120 or any(
        ord(character) < 32 or ord(character) == 127 for character in name
    ):
        raise RegistryError(
            422,
            "invalid_model_name",
            "Model names must contain between 1 and 120 printable characters.",
        )
    return name


def _normalise_description(value: str | None) -> str | None:
    if value is None:
        return None
    description = value.strip()
    if len(description) > 2000:
        raise RegistryError(
            422,
            "invalid_model_description",
            "Model descriptions cannot exceed 2,000 characters.",
        )
    return description or None


def _lock_owner(db: Session, owner_id: UUID) -> None:
    if db.scalar(select(User.id).where(User.id == owner_id).with_for_update()) is None:
        raise RegistryError(401, "authentication_required", "An authenticated owner is required.")


def _source_run(
    db: Session, owner_id: UUID, training_job_id: UUID
) -> tuple[TrainingJob, DatasetVersion, Dataset]:
    row = db.execute(
        select(TrainingJob, DatasetVersion, Dataset)
        .join(DatasetVersion, DatasetVersion.id == TrainingJob.dataset_version_id)
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(
            TrainingJob.id == training_job_id,
            TrainingJob.owner_id == owner_id,
            Dataset.owner_id == owner_id,
        )
        .with_for_update(of=TrainingJob)
    ).one_or_none()
    if row is None:
        raise RegistryError(404, "training_run_not_found", "The training run was not found.")
    job, dataset_version, dataset = row
    if job.status != "succeeded":
        raise RegistryError(
            409,
            "training_run_not_succeeded",
            "Only successfully completed training runs can be registered.",
        )
    if not job.artifact_storage_key or not job.artifact_size_bytes:
        raise RegistryError(
            409,
            "training_artifact_unavailable",
            "The successful training run does not have a registered model artifact.",
        )
    return job, dataset_version, dataset


def _evaluation_snapshot(result: dict[str, Any] | None) -> dict[str, object]:
    partitions = result.get("partitions") if isinstance(result, dict) else None
    if not isinstance(partitions, dict):
        return {"partitions": {}}

    snapshot: dict[str, object] = {}
    for partition_name in ("train", "validation", "test"):
        partition = partitions.get(partition_name)
        if not isinstance(partition, dict):
            continue
        rows = partition.get("rows")
        raw_metrics = partition.get("metrics")
        metrics: dict[str, float] = {}
        if isinstance(raw_metrics, dict):
            for key, value in raw_metrics.items():
                if isinstance(key, str) and type(value) in (int, float) and math.isfinite(value):
                    metrics[key] = float(value)
        entry: dict[str, object] = {"metrics": metrics}
        if type(rows) is int and rows >= 0:
            entry["rows"] = rows
        snapshot[partition_name] = entry
    return {"partitions": snapshot}


def _storage_pair_size(settings: Settings, storage_key: str, expected_size: int) -> int:
    artifact_path = resolve_storage_path(settings, storage_key)
    manifest_path = resolve_storage_path(settings, f"{storage_key}.manifest.json")
    if not artifact_path.is_file() or not manifest_path.is_file():
        raise RegistryError(
            409,
            "training_artifact_unavailable",
            "The training artifact or its manifest is missing from private storage.",
        )
    try:
        actual_size = artifact_path.stat().st_size + manifest_path.stat().st_size
    except OSError as exc:
        raise StorageUnavailable("The source model artifact could not be inspected.") from exc
    if actual_size <= 0 or actual_size != expected_size:
        raise RegistryError(
            409,
            "training_artifact_metadata_mismatch",
            "The training artifact size no longer matches the saved training metadata.",
        )
    return actual_size


def _journal_failed_cleanup(
    db: Session,
    settings: Settings,
    *,
    version_id: UUID,
    cleanup_keys: tuple[str, ...],
) -> None:
    failed_keys: list[str] = []
    for key in cleanup_keys:
        try:
            remove_storage_key(settings, key)
        except StorageUnavailable:
            failed_keys.append(key)
    if not failed_keys:
        return

    try:
        for key in failed_keys:
            entry = db.scalar(
                select(StorageDeletion).where(StorageDeletion.storage_key == key).with_for_update()
            )
            if entry is None:
                db.add(
                    StorageDeletion(
                        storage_key=key,
                        file_kind="model_artifact",
                        source_type="model_version",
                        source_id=version_id,
                        status="pending",
                    )
                )
            else:
                entry.file_kind = "model_artifact"
                entry.source_type = "model_version"
                entry.source_id = version_id
                entry.status = "pending"
                entry.next_attempt_at = datetime.now(UTC)
                entry.last_error_code = None
                entry.completed_at = None
        db.commit()
    except Exception:
        db.rollback()
        # The grace-period reconciler remains the recovery path if the journal is unavailable.
        return


def _integrity_error_code(exc: IntegrityError) -> str:
    original = str(exc.orig)
    if "uq_models_owner_name_ci" in original:
        return "model_name_conflict"
    if "uq_model_versions_source_run" in original:
        return "training_run_already_registered"
    if "uq_model_versions_number" in original:
        return "model_version_conflict"
    return "registry_conflict"


def _cleanup_unpublished_version(
    db: Session,
    settings: Settings,
    *,
    version_id: UUID,
    cleanup_keys: tuple[str, ...],
    files_may_exist: bool,
    commit_attempted: bool,
    commit_succeeded: bool,
) -> None:
    """Delete files only when the database can confirm no version references them."""
    if not files_may_exist or commit_succeeded:
        return
    if commit_attempted:
        try:
            persisted_id = db.scalar(select(ModelVersion.id).where(ModelVersion.id == version_id))
        except Exception:
            # A commit outcome that cannot be read back is uncertain. Keep the files; the
            # reconciler will remove them later only if PostgreSQL confirms they are orphaned.
            return
        if persisted_id is not None:
            return
    _journal_failed_cleanup(
        db,
        settings,
        version_id=version_id,
        cleanup_keys=cleanup_keys,
    )


def register_model_version(
    db: Session,
    settings: Settings,
    *,
    owner_id: UUID,
    training_job_id: UUID,
    model_id: UUID | None = None,
    name: str | None = None,
    description: str | None = None,
) -> tuple[Model, ModelVersion]:
    """Create a model with its first version or append the next version transactionally."""
    version_id = uuid4()
    destination_key = ""
    final_keys: tuple[str, ...] = ()
    files_may_exist = False
    commit_attempted = False
    commit_succeeded = False

    try:
        # All quota-bearing writers take this lock before reading owner storage usage.
        _lock_owner(db, owner_id)
        model: Model
        if model_id is None:
            if name is None:
                raise RegistryError(422, "model_name_required", "A model name is required.")
            normalized_name = _normalise_name(name)
            normalized_description = _normalise_description(description)
            existing = db.scalar(
                select(Model.id).where(
                    Model.owner_id == owner_id,
                    func.lower(Model.name) == normalized_name.lower(),
                )
            )
            if existing is not None:
                raise RegistryError(
                    409, "model_name_conflict", "A model with this name already exists."
                )
            model = Model(
                id=uuid4(),
                owner_id=owner_id,
                name=normalized_name,
                description=normalized_description,
            )
            db.add(model)
            db.flush()
            version_number = 1
        else:
            existing_model = db.scalar(
                select(Model)
                .where(Model.id == model_id, Model.owner_id == owner_id)
                .with_for_update()
            )
            if existing_model is None:
                raise RegistryError(404, "model_not_found", "The model was not found.")
            model = existing_model
            latest_number = db.scalar(
                select(func.max(ModelVersion.version_number)).where(
                    ModelVersion.model_id == model.id
                )
            )
            version_number = int(latest_number or 0) + 1

        job, dataset_version, dataset = _source_run(db, owner_id, training_job_id)
        source_storage_key = job.artifact_storage_key
        source_artifact_size = job.artifact_size_bytes
        if source_storage_key is None or source_artifact_size is None:
            raise RegistryError(
                409,
                "training_artifact_unavailable",
                "The successful training run does not have a registered model artifact.",
            )
        if (
            db.scalar(
                select(ModelVersion.id).where(
                    ModelVersion.model_id == model.id,
                    ModelVersion.source_training_job_id == job.id,
                )
            )
            is not None
        ):
            raise RegistryError(
                409,
                "training_run_already_registered",
                "This training run is already registered in the selected model.",
            )

        source_size = _storage_pair_size(settings, source_storage_key, source_artifact_size)
        used_bytes = owner_storage_usage_bytes(db, owner_id)
        quota_bytes = settings.user_storage_quota_mb * MEBIBYTE
        if used_bytes + source_size > quota_bytes:
            raise RegistryError(
                413,
                "storage_quota_exceeded",
                "Registering another model version would exceed the owner's storage quota.",
            )

        destination_key = f"models/{owner_id}/{model.id}/{version_id}/model.skops"
        final_keys = (destination_key, f"{destination_key}.manifest.json")
        files_may_exist = True
        artifact = publish_model_version_artifact(
            settings,
            source_storage_key=source_storage_key,
            destination_storage_key=destination_key,
            expected_total_size_bytes=source_size,
            expected_algorithm_id=job.algorithm_id,
            expected_task_type=job.task_type,
            expected_matrix_format=job.matrix_format,
        )
        version = ModelVersion(
            id=version_id,
            model_id=model.id,
            owner_id=owner_id,
            version_number=version_number,
            source_training_job_id=job.id,
            dataset_id=dataset.id,
            dataset_version_id=dataset_version.id,
            dataset_name=dataset.name,
            dataset_version_number=dataset_version.version_number,
            task_type=job.task_type,
            algorithm_id=job.algorithm_id,
            matrix_format=job.matrix_format,
            algorithm_parameters=dict(job.algorithm_parameters),
            experiment_config=dict(job.experiment_config),
            evaluation_snapshot=_evaluation_snapshot(job.result),
            artifact_storage_key=artifact.storage_key,
            artifact_size_bytes=artifact.artifact_size_bytes,
            artifact_sha256=artifact.artifact_sha256,
            manifest_size_bytes=artifact.manifest_size_bytes,
            manifest_metadata=artifact.manifest_metadata,
        )
        model.updated_at = datetime.now(UTC)
        db.add(version)
        commit_attempted = True
        db.commit()
        commit_succeeded = True
        db.refresh(model)
        db.refresh(version)
        return model, version
    except RegistryError:
        db.rollback()
        _cleanup_unpublished_version(
            db,
            settings,
            version_id=version_id,
            cleanup_keys=final_keys,
            files_may_exist=files_may_exist,
            commit_attempted=commit_attempted,
            commit_succeeded=commit_succeeded,
        )
        raise
    except (ModelArtifactError, StorageQuotaExceeded, StorageSpaceLow, StorageUnavailable):
        db.rollback()
        _cleanup_unpublished_version(
            db,
            settings,
            version_id=version_id,
            cleanup_keys=final_keys,
            files_may_exist=files_may_exist,
            commit_attempted=commit_attempted,
            commit_succeeded=commit_succeeded,
        )
        raise
    except IntegrityError as exc:
        db.rollback()
        _cleanup_unpublished_version(
            db,
            settings,
            version_id=version_id,
            cleanup_keys=final_keys,
            files_may_exist=files_may_exist,
            commit_attempted=commit_attempted,
            commit_succeeded=commit_succeeded,
        )
        code = _integrity_error_code(exc)
        message = {
            "model_name_conflict": "A model with this name already exists.",
            "training_run_already_registered": "This training run is already registered in the selected model.",
            "model_version_conflict": "The next model version could not be allocated safely.",
        }.get(code, "The model registry change conflicts with an existing record.")
        raise RegistryError(409, code, message) from exc
    except Exception:
        db.rollback()
        _cleanup_unpublished_version(
            db,
            settings,
            version_id=version_id,
            cleanup_keys=final_keys,
            files_may_exist=files_may_exist,
            commit_attempted=commit_attempted,
            commit_succeeded=commit_succeeded,
        )
        raise


def update_model(
    db: Session,
    *,
    owner_id: UUID,
    model_id: UUID,
    name: str | None,
    description: str | None,
    update_name: bool,
    update_description: bool,
) -> Model:
    """Update only mutable model-level display metadata under the owner lock."""
    try:
        _lock_owner(db, owner_id)
        model = db.scalar(
            select(Model).where(Model.id == model_id, Model.owner_id == owner_id).with_for_update()
        )
        if model is None:
            raise RegistryError(404, "model_not_found", "The model was not found.")
        if update_name:
            if name is None:
                raise RegistryError(422, "invalid_model_name", "Model names cannot be null.")
            model.name = _normalise_name(name)
        if update_description:
            model.description = _normalise_description(description)
        model.updated_at = datetime.now(UTC)
        db.commit()
        db.refresh(model)
        return model
    except RegistryError:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        code = _integrity_error_code(exc)
        raise RegistryError(
            409,
            code,
            "A model with this name already exists."
            if code == "model_name_conflict"
            else "The model update conflicts with an existing record.",
        ) from exc

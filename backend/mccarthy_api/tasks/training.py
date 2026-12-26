"""Durable model-training dispatch, worker leases, retries and safe artifact publication."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import UUID

import pandas as pd  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]
from billiard.exceptions import SoftTimeLimitExceeded  # type: ignore[import-untyped]
from celery.app.task import Task  # type: ignore[import-untyped]
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.accounts.models import User
from mccarthy_api.celery_app import celery_app, celery_task
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import Settings, get_settings
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob, TrainingJobLog
from mccarthy_api.datasets.storage import (
    MEBIBYTE,
    StorageSpaceLow,
    StorageUnavailable,
    ensure_storage_reserve,
    remove_storage_key,
    resolve_storage_path,
)
from mccarthy_ml.algorithms import AlgorithmConfigurationError, validate_algorithm_configuration
from mccarthy_ml.artifacts import ModelArtifactError, save_model_artifact
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    ExperimentPreviewError,
    FeaturePreparation,
    PreviewLimits,
    SplitPreparation,
)
from mccarthy_ml.training import TrainingPipelineError, run_training_evaluation

logger = logging.getLogger("mccarthy_api.training")
MAX_DISPATCH_BATCH = 20
RETRY_BASE_SECONDS = 15
RETRY_MAX_SECONDS = 300
_NUMERIC_PROFILE_TYPES = {"integer", "float", "int", "number", "numeric", "double"}
_STAGES = {
    "queued",
    "loading",
    "preparing",
    "fitting",
    "evaluating",
    "saving",
    "completed",
    "failed",
    "cancelled",
}


class LostTrainingLease(RuntimeError):
    """The current task delivery no longer owns the durable job lease."""


class TrainingCancelled(RuntimeError):
    """Cancellation was requested and reached a safe worker boundary."""


@dataclass(frozen=True, slots=True)
class _ClaimedTrainingJob:
    job_id: UUID
    owner_id: UUID
    dataset_version_id: UUID
    task_type: Literal["classification", "regression"]
    algorithm_id: str
    algorithm_parameters: dict[str, object]
    experiment_config: dict[str, object]
    matrix_format: Literal["dense", "sparse"]
    memory_estimate_bytes: int
    memory_budget_bytes: int
    train_rows: int
    generated_feature_count: int
    attempt_count: int


def _engine_and_factory(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    engine = create_database_engine(settings)
    return engine, create_session_factory(engine)


def _append_log(db: Session, job_id: UUID, stage: str, message: str) -> None:
    db.add(TrainingJobLog(job_id=job_id, stage=stage, message=message[:255]))


def _claim_job(
    db: Session, job_id: UUID, task_id: str, settings: Settings
) -> _ClaimedTrainingJob | None:
    """Claim only queued work, respecting owner concurrency and duplicate delivery."""
    owner_id = db.scalar(select(TrainingJob.owner_id).where(TrainingJob.id == job_id))
    if owner_id is None:
        db.rollback()
        return None
    owner = db.scalar(select(User.id).where(User.id == owner_id).with_for_update())
    if owner is None:
        db.rollback()
        return None
    running = db.scalar(
        select(func.count())
        .select_from(TrainingJob)
        .where(TrainingJob.owner_id == owner_id, TrainingJob.status == "running")
    )
    if int(running or 0) >= settings.max_running_jobs_per_user:
        db.rollback()
        return None

    now = datetime.now(UTC)
    claimed = db.scalar(
        update(TrainingJob)
        .where(
            TrainingJob.id == job_id,
            TrainingJob.status == "queued",
            TrainingJob.next_attempt_at <= now,
        )
        .values(
            status="running",
            stage="loading",
            attempt_count=TrainingJob.attempt_count + 1,
            celery_task_id=task_id,
            started_at=now,
            heartbeat_at=now,
            completed_at=None,
            error_code=None,
            cancel_requested=False,
            last_dispatched_at=TrainingJob.last_dispatched_at,
        )
        .returning(TrainingJob.id)
    )
    if claimed is None:
        db.rollback()
        return None
    job = db.get(TrainingJob, job_id)
    if job is None:
        db.rollback()
        return None
    _append_log(db, job_id, "loading", "Worker claimed the job and is loading its source snapshot.")
    result = _ClaimedTrainingJob(
        job_id=job.id,
        owner_id=job.owner_id,
        dataset_version_id=job.dataset_version_id,
        task_type=cast(Literal["classification", "regression"], job.task_type),
        algorithm_id=job.algorithm_id,
        algorithm_parameters=dict(job.algorithm_parameters),
        experiment_config=dict(job.experiment_config),
        matrix_format=cast(Literal["dense", "sparse"], job.matrix_format),
        memory_estimate_bytes=job.memory_estimate_bytes,
        memory_budget_bytes=job.memory_budget_bytes,
        train_rows=job.train_rows,
        generated_feature_count=job.generated_feature_count,
        attempt_count=job.attempt_count,
    )
    db.commit()
    return result


def _heartbeat(factory: sessionmaker[Session], job_id: UUID, task_id: str) -> bool:
    """Refresh a lease only for its current delivery; return the persisted cancel flag."""
    with factory() as db:
        row = db.execute(
            update(TrainingJob)
            .where(
                TrainingJob.id == job_id,
                TrainingJob.status == "running",
                TrainingJob.celery_task_id == task_id,
            )
            .values(heartbeat_at=datetime.now(UTC))
            .returning(TrainingJob.cancel_requested)
        ).one_or_none()
        db.commit()
        if row is None:
            raise LostTrainingLease
        return bool(row[0])


def _stage(
    factory: sessionmaker[Session], job_id: UUID, task_id: str, stage: str, message: str
) -> None:
    """Persist a real lifecycle transition and one bounded, cursor-addressable log entry."""
    if stage not in _STAGES:
        raise ValueError("Unknown training stage")
    with factory() as db:
        row = db.execute(
            update(TrainingJob)
            .where(
                TrainingJob.id == job_id,
                TrainingJob.status == "running",
                TrainingJob.celery_task_id == task_id,
            )
            .values(stage=stage, heartbeat_at=datetime.now(UTC))
            .returning(TrainingJob.cancel_requested)
        ).one_or_none()
        if row is None:
            db.rollback()
            raise LostTrainingLease
        _append_log(db, job_id, stage, message)
        db.commit()
        if bool(row[0]):
            raise TrainingCancelled


def _heartbeat_loop(
    factory: sessionmaker[Session],
    job_id: UUID,
    task_id: str,
    interval_seconds: int,
    stop: threading.Event,
    lost_lease: threading.Event,
    cancellation: threading.Event,
) -> None:
    """Keep the lease alive while scikit-learn is inside a non-interruptible fit call."""
    while not stop.wait(interval_seconds):
        try:
            if _heartbeat(factory, job_id, task_id):
                cancellation.set()
        except LostTrainingLease:
            lost_lease.set()
            return
        except Exception as exc:
            logger.warning(
                "Training heartbeat could not be refreshed",
                extra={"exception_type": type(exc).__name__},
            )


def _load_version(
    factory: sessionmaker[Session], claimed: _ClaimedTrainingJob
) -> tuple[str, dict[str, object]]:
    with factory() as db:
        row = db.execute(
            select(DatasetVersion.parquet_storage_key, DatasetVersion.profile)
            .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
            .where(
                DatasetVersion.id == claimed.dataset_version_id,
                DatasetVersion.status == "ready",
                DatasetVersion.parquet_storage_key.is_not(None),
                Dataset.owner_id == claimed.owner_id,
            )
        ).one_or_none()
    if row is None or row[0] is None or not isinstance(row[1], dict):
        raise TrainingPipelineError(
            "dataset_snapshot_unavailable",
            "The ready source snapshot or its profile is unavailable.",
        )
    return str(row[0]), row[1]


def _experiment_config(
    claimed: _ClaimedTrainingJob, profile: dict[str, object], settings: Settings
) -> ExperimentPreviewConfig:
    columns = profile.get("columns")
    if not isinstance(columns, list):
        raise TrainingPipelineError(
            "dataset_profile_unavailable", "The source column profile is invalid."
        )
    profile_by_name = {
        str(column["name"]): column
        for column in columns
        if isinstance(column, dict) and isinstance(column.get("name"), str)
    }
    raw_features = claimed.experiment_config.get("features")
    if not isinstance(raw_features, list) or not raw_features:
        raise TrainingPipelineError(
            "invalid_experiment_config", "The stored feature configuration is invalid."
        )
    features: list[FeaturePreparation] = []
    for item in raw_features:
        if not isinstance(item, dict) or not isinstance(item.get("column"), str):
            raise TrainingPipelineError(
                "invalid_experiment_config", "A stored feature definition is invalid."
            )
        column = item["column"]
        column_profile = profile_by_name.get(column)
        column_type = column_profile.get("type") if column_profile else None
        if not isinstance(column_type, str) or column_type.lower() in {"date", "datetime"}:
            raise TrainingPipelineError(
                "unsupported_feature_type", "A selected source feature is no longer supported."
            )
        missing_strategy = item.get("missing_strategy")
        fill_value = item.get("fill_value", "0")
        encoding = item.get("encoding", "one_hot")
        ordinal_categories = item.get("ordinal_categories", [])
        if (
            not isinstance(missing_strategy, str)
            or not isinstance(fill_value, str)
            or encoding not in {"one_hot", "ordinal"}
            or not isinstance(ordinal_categories, list)
            or any(not isinstance(value, str) for value in ordinal_categories)
        ):
            raise TrainingPipelineError(
                "invalid_experiment_config", "A stored feature option is invalid."
            )
        features.append(
            FeaturePreparation(
                name=column,
                kind="numeric" if column_type.lower() in _NUMERIC_PROFILE_TYPES else "categorical",
                missing_strategy=cast(
                    Literal["mean", "median", "most_frequent", "constant", "drop_rows"],
                    missing_strategy,
                ),
                fill_value=fill_value,
                encoding=cast(Literal["one_hot", "ordinal"], encoding),
                ordinal_categories=tuple(ordinal_categories),
            )
        )
    target = claimed.experiment_config.get("target_column")
    task_type = claimed.experiment_config.get("task_type")
    if (
        not isinstance(target, str)
        or target not in profile_by_name
        or task_type != claimed.task_type
    ):
        raise TrainingPipelineError(
            "invalid_experiment_config", "The stored target or task is invalid."
        )
    split_values = {
        name: claimed.experiment_config.get(name)
        for name in (
            "train_percent",
            "validation_percent",
            "test_percent",
            "random_seed",
            "stratify",
        )
    }
    train_percent = split_values["train_percent"]
    validation_percent = split_values["validation_percent"]
    test_percent = split_values["test_percent"]
    random_seed = split_values["random_seed"]
    stratify = split_values["stratify"]
    if (
        not isinstance(train_percent, (int, float))
        or isinstance(train_percent, bool)
        or not isinstance(validation_percent, (int, float))
        or isinstance(validation_percent, bool)
        or not isinstance(test_percent, (int, float))
        or isinstance(test_percent, bool)
        or type(random_seed) is not int
        or type(stratify) is not bool
    ):
        raise TrainingPipelineError(
            "invalid_experiment_config", "The stored split configuration is invalid."
        )
    requested_matrix_format = claimed.experiment_config.get("matrix_format")
    if requested_matrix_format not in {"auto", "dense", "sparse"}:
        raise TrainingPipelineError(
            "invalid_experiment_config", "The stored matrix format is invalid."
        )
    if requested_matrix_format != "auto" and requested_matrix_format != claimed.matrix_format:
        raise TrainingPipelineError(
            "invalid_experiment_config", "The requested and admitted matrix formats do not match."
        )
    return ExperimentPreviewConfig(
        task_type=claimed.task_type,
        target_column=target,
        features=tuple(features),
        split=SplitPreparation(
            train_percent=float(train_percent),
            validation_percent=float(validation_percent),
            test_percent=float(test_percent),
            random_seed=random_seed,
            stratify=stratify,
        ),
        remove_duplicates=bool(claimed.experiment_config.get("remove_duplicates", False)),
        # CP4 persisted the effective matrix choice separately from the original "auto" request.
        # Pin that admitted choice so changes in current heuristics cannot silently switch formats.
        matrix_format=claimed.matrix_format,
        limits=PreviewLimits(
            max_categories_per_feature=settings.max_categories_per_feature,
            max_generated_features=settings.max_generated_features,
            memory_budget_mb=settings.train_memory_budget_mb,
            memory_safety_factor=settings.memory_safety_factor,
        ),
    )


def _read_training_frame(
    settings: Settings, storage_key: str, config: ExperimentPreviewConfig
) -> pd.DataFrame:
    """Validate projected Parquet size and load only the user-selected source columns."""
    path = resolve_storage_path(settings, storage_key)
    parquet = pq.ParquetFile(path)
    requested = [config.target_column, *(feature.name for feature in config.features)]
    if len(requested) != len(set(requested)) or not set(requested).issubset(
        parquet.schema_arrow.names
    ):
        raise TrainingPipelineError(
            "dataset_snapshot_mismatch", "The selected source columns are unavailable."
        )
    indexes = {name: index for index, name in enumerate(parquet.schema_arrow.names)}
    projected_bytes = sum(
        parquet.metadata.row_group(row_group).column(indexes[name]).total_uncompressed_size
        for row_group in range(parquet.metadata.num_row_groups)
        for name in requested
    )
    budget_bytes = settings.train_memory_budget_mb * MEBIBYTE
    if projected_bytes * settings.memory_safety_factor > budget_bytes:
        raise TrainingPipelineError(
            "training_input_memory_exceeded",
            "The selected source columns exceed the worker-side input memory budget.",
        )
    return pq.read_table(path, columns=requested).to_pandas()


def _training_artifact(
    settings: Settings, claimed: _ClaimedTrainingJob, training_result: object
) -> tuple[str, int]:
    from mccarthy_ml.training import TrainingResult

    if not isinstance(training_result, TrainingResult):
        raise TrainingPipelineError("training_result_invalid", "The training result is invalid.")
    storage_key = (
        f"artifacts/{claimed.owner_id}/{claimed.job_id}/attempt-{claimed.attempt_count}.skops"
    )
    path = resolve_storage_path(settings, storage_key)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    ensure_storage_reserve(settings)
    try:
        save_model_artifact(
            training_result.fitted_pipeline,
            path,
            algorithm_id=claimed.algorithm_id,
            task_type=training_result.task_type,
            matrix_format=training_result.matrix_format,
            feature_names=training_result.feature_names,
            verification_features=training_result.verification_features,
        )
        manifest_path = path.with_name(path.name + ".manifest.json")
        return storage_key, path.stat().st_size + manifest_path.stat().st_size
    except Exception:
        path.unlink(missing_ok=True)
        path.with_name(path.name + ".manifest.json").unlink(missing_ok=True)
        raise


def _remove_training_artifact(settings: Settings, storage_key: str) -> None:
    """Remove an unpublished artifact and its adjacent manifest from private storage."""
    for key in (storage_key, f"{storage_key}.manifest.json"):
        try:
            remove_storage_key(settings, key)
        except StorageUnavailable:
            logger.warning("Unpublished training artifact could not be removed")


def _job_for_lease(db: Session, job_id: UUID, task_id: str) -> TrainingJob | None:
    return db.scalar(
        select(TrainingJob)
        .where(
            TrainingJob.id == job_id,
            TrainingJob.status == "running",
            TrainingJob.celery_task_id == task_id,
        )
        .with_for_update()
    )


def _complete_success(
    db: Session,
    claimed: _ClaimedTrainingJob,
    task_id: str,
    result: dict[str, object],
    artifact_key: str,
    artifact_size: int,
    settings: Settings,
) -> Literal["succeeded", "cancelled", "quota_exceeded", "lease_lost"]:
    """Commit results and artifact reference atomically, honoring cancellation and owner quota."""
    if db.scalar(select(User.id).where(User.id == claimed.owner_id).with_for_update()) is None:
        db.rollback()
        return "lease_lost"
    job = _job_for_lease(db, claimed.job_id, task_id)
    if job is None:
        db.rollback()
        return "lease_lost"
    now = datetime.now(UTC)
    if job.cancel_requested:
        job.status = "cancelled"
        job.stage = "cancelled"
        job.completed_at = now
        job.error_code = None
        _append_log(db, job.id, "cancelled", "Job cancelled at a safe completion boundary.")
        db.commit()
        return "cancelled"

    used_dataset_bytes = db.scalar(
        select(
            func.coalesce(func.sum(DatasetVersion.raw_size_bytes), 0)
            + func.coalesce(func.sum(DatasetVersion.parquet_size_bytes), 0)
        )
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(Dataset.owner_id == claimed.owner_id)
    )
    used_artifact_bytes = db.scalar(
        select(func.coalesce(func.sum(TrainingJob.artifact_size_bytes), 0)).where(
            TrainingJob.owner_id == claimed.owner_id,
            TrainingJob.artifact_storage_key.is_not(None),
        )
    )
    quota_bytes = settings.user_storage_quota_mb * MEBIBYTE
    if int(used_dataset_bytes or 0) + int(used_artifact_bytes or 0) + artifact_size > quota_bytes:
        job.status = "failed"
        job.stage = "failed"
        job.completed_at = now
        job.error_code = "storage_quota_exceeded"
        _append_log(
            db, job.id, "failed", "The model artifact would exceed the owner storage quota."
        )
        db.commit()
        return "quota_exceeded"

    job.status = "succeeded"
    job.stage = "completed"
    job.completed_at = now
    job.heartbeat_at = now
    job.error_code = None
    job.result = result
    job.artifact_storage_key = artifact_key
    job.artifact_size_bytes = artifact_size
    _append_log(
        db, job.id, "completed", "Training, evaluation and safe artifact verification completed."
    )
    db.commit()
    return "succeeded"


def _finish_cancelled(factory: sessionmaker[Session], job_id: UUID, task_id: str) -> None:
    with factory() as db:
        job = _job_for_lease(db, job_id, task_id)
        if job is None:
            db.rollback()
            return
        job.status = "cancelled"
        job.stage = "cancelled"
        job.completed_at = datetime.now(UTC)
        job.error_code = None
        _append_log(db, job.id, "cancelled", "Job cancelled at a safe worker boundary.")
        db.commit()


def _finish_failed(
    factory: sessionmaker[Session], job_id: UUID, task_id: str, error_code: str, message: str
) -> None:
    with factory() as db:
        job = _job_for_lease(db, job_id, task_id)
        if job is None:
            db.rollback()
            return
        if job.cancel_requested:
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at = datetime.now(UTC)
            job.error_code = None
            _append_log(db, job.id, "cancelled", "Job cancelled at a safe failure boundary.")
        else:
            job.status = "failed"
            job.stage = "failed"
            job.completed_at = datetime.now(UTC)
            job.error_code = error_code
            _append_log(db, job.id, "failed", message)
        db.commit()


def _retry_or_fail(
    factory: sessionmaker[Session],
    claimed: _ClaimedTrainingJob,
    task_id: str,
    settings: Settings,
    error_code: str,
) -> None:
    """Persist an exponential bounded retry or a stable terminal failure."""
    with factory() as db:
        job = _job_for_lease(db, claimed.job_id, task_id)
        if job is None:
            db.rollback()
            return
        now = datetime.now(UTC)
        if job.cancel_requested:
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at = now
            job.error_code = None
            _append_log(db, job.id, "cancelled", "Job cancelled before retry scheduling.")
        elif claimed.attempt_count >= settings.training_max_attempts:
            job.status = "failed"
            job.stage = "failed"
            job.completed_at = now
            job.error_code = error_code
            _append_log(db, job.id, "failed", "Training failed after the maximum retry attempts.")
        else:
            delay = min(RETRY_MAX_SECONDS, RETRY_BASE_SECONDS * 2 ** (claimed.attempt_count - 1))
            job.status = "queued"
            job.stage = "queued"
            job.next_attempt_at = now + timedelta(seconds=delay)
            job.last_dispatched_at = None
            job.celery_task_id = None
            job.started_at = None
            job.heartbeat_at = None
            job.completed_at = None
            job.error_code = error_code
            _append_log(
                db, job.id, "queued", f"Temporary failure; retry scheduled in {delay} seconds."
            )
        db.commit()


def _reconcile_stale_jobs(db: Session, settings: Settings, now: datetime) -> int:
    """Recover expired leases with bounded attempts; never mutate an active heartbeat."""
    cutoff = now - timedelta(seconds=settings.training_stale_after_seconds)
    stale = list(
        db.scalars(
            select(TrainingJob)
            .where(
                TrainingJob.status == "running",
                or_(TrainingJob.heartbeat_at < cutoff, TrainingJob.heartbeat_at.is_(None)),
            )
            .order_by(TrainingJob.heartbeat_at)
            .limit(MAX_DISPATCH_BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for job in stale:
        if job.cancel_requested:
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at = now
            job.error_code = None
            _append_log(
                db, job.id, "cancelled", "Worker lease expired after cancellation was requested."
            )
        elif job.attempt_count >= settings.training_max_attempts:
            job.status = "failed"
            job.stage = "failed"
            job.completed_at = now
            job.error_code = "worker_lost"
            _append_log(
                db, job.id, "failed", "Worker heartbeat expired; retry limit was exhausted."
            )
        else:
            job.status = "queued"
            job.stage = "queued"
            job.next_attempt_at = now
            job.last_dispatched_at = None
            job.celery_task_id = None
            job.started_at = None
            job.heartbeat_at = None
            job.error_code = "worker_lost"
            _append_log(
                db, job.id, "queued", "Worker heartbeat expired; job was returned to the queue."
            )
    return len(stale)


def _dispatch_due_jobs(db: Session, settings: Settings, now: datetime) -> list[UUID]:
    """Reserve a bounded outbox batch in PostgreSQL before publishing to Redis."""
    dispatch_cutoff = now - timedelta(seconds=settings.training_dispatch_grace_seconds)
    jobs = list(
        db.scalars(
            select(TrainingJob)
            .where(
                TrainingJob.status == "queued",
                TrainingJob.cancel_requested.is_(False),
                TrainingJob.next_attempt_at <= now,
                or_(
                    TrainingJob.last_dispatched_at.is_(None),
                    TrainingJob.last_dispatched_at <= dispatch_cutoff,
                ),
            )
            .order_by(TrainingJob.created_at, TrainingJob.id)
            .limit(MAX_DISPATCH_BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for job in jobs:
        job.last_dispatched_at = now
    return [job.id for job in jobs]


@celery_task(name="mccarthy_api.tasks.training.process_training_job", bind=True)
def process_training_job(task: Task, job_id: str) -> None:
    """Claim, train, evaluate, verify and publish one model under a renewable DB lease."""
    settings = get_settings()
    engine, factory = _engine_and_factory(settings)
    task_id = task.request.id or job_id
    claimed: _ClaimedTrainingJob | None = None
    artifact_key: str | None = None
    stop = threading.Event()
    lost_lease = threading.Event()
    cancellation = threading.Event()
    heartbeat_thread: threading.Thread | None = None
    try:
        try:
            parsed_id = UUID(job_id)
        except ValueError:
            return
        task_id = task.request.id or f"local-{parsed_id.hex}"
        with factory() as db:
            claimed = _claim_job(db, parsed_id, task_id, settings)
        if claimed is None:
            return

        heartbeat_thread = threading.Thread(
            target=_heartbeat_loop,
            args=(
                factory,
                claimed.job_id,
                task_id,
                settings.training_heartbeat_interval_seconds,
                stop,
                lost_lease,
                cancellation,
            ),
            name=f"training-heartbeat-{claimed.job_id.hex[:8]}",
            daemon=True,
        )
        heartbeat_thread.start()

        def checkpoint() -> None:
            if lost_lease.is_set():
                raise LostTrainingLease
            if cancellation.is_set() or _heartbeat(factory, claimed.job_id, task_id):
                cancellation.set()
                raise TrainingCancelled

        def set_stage(stage_name: str) -> None:
            checkpoint()
            messages = {
                "preparing": "Validating the stored preparation settings and deterministic split.",
                "fitting": "Fitting preprocessing and the selected estimator on training rows.",
                "evaluating": "Evaluating held-out partitions and calculating bounded metrics.",
            }
            _stage(factory, claimed.job_id, task_id, stage_name, messages[stage_name])

        def verify_prepared(preview: dict[str, object]) -> None:
            memory_estimate = preview.get("memory_estimate")
            split_rows = preview.get("split_rows")
            if not isinstance(memory_estimate, dict) or not isinstance(split_rows, dict):
                raise TrainingPipelineError(
                    "training_preview_invalid", "The worker preparation result is invalid."
                )
            selected_bytes = memory_estimate.get("selected_bytes")
            budget_bytes = memory_estimate.get("budget_bytes")
            if (
                preview.get("matrix_format") != claimed.matrix_format
                or split_rows.get("train") != claimed.train_rows
                or preview.get("generated_feature_count") != claimed.generated_feature_count
                or selected_bytes != claimed.memory_estimate_bytes
                or budget_bytes != settings.train_memory_budget_mb * MEBIBYTE
                or type(selected_bytes) is not int
                or selected_bytes > claimed.memory_budget_bytes
            ):
                raise TrainingPipelineError(
                    "training_admission_changed",
                    "Current worker limits or source metadata no longer match the admitted configuration.",
                )

        checkpoint()
        storage_key, profile = _load_version(factory, claimed)
        config = _experiment_config(claimed, profile, settings)
        frame = _read_training_frame(settings, storage_key, config)
        validate_algorithm_configuration(
            claimed.algorithm_id,
            config.task_type,
            claimed.algorithm_parameters,
            matrix_format=claimed.matrix_format,
        )
        checkpoint()
        training_result = run_training_evaluation(
            frame,
            config,
            claimed.algorithm_id,
            claimed.algorithm_parameters,
            n_jobs=settings.train_n_jobs,
            on_stage=set_stage,
            on_prepared=verify_prepared,
            on_checkpoint=checkpoint,
        )
        checkpoint()
        _stage(
            factory,
            claimed.job_id,
            task_id,
            "saving",
            "Saving and verifying the model with the fixed skops trust policy.",
        )
        checkpoint()
        artifact_key, artifact_size = _training_artifact(settings, claimed, training_result)
        checkpoint()
        with factory() as db:
            outcome = _complete_success(
                db,
                claimed,
                task_id,
                training_result.as_dict(),
                artifact_key,
                artifact_size,
                settings,
            )
        if outcome != "succeeded":
            _remove_training_artifact(settings, artifact_key)
    except TrainingCancelled:
        if claimed is not None:
            _finish_cancelled(factory, claimed.job_id, task_id)
            if artifact_key is not None:
                _remove_training_artifact(settings, artifact_key)
    except LostTrainingLease:
        if artifact_key is not None:
            _remove_training_artifact(settings, artifact_key)
    except (
        AlgorithmConfigurationError,
        ExperimentPreviewError,
        TrainingPipelineError,
        ModelArtifactError,
    ) as exc:
        if claimed is not None:
            logger.warning(
                "Training job failed validation or execution",
                extra={"error_code": getattr(exc, "code", "training_error")},
            )
            if artifact_key is not None:
                _remove_training_artifact(settings, artifact_key)
            code = getattr(exc, "code", "training_error")
            _finish_failed(
                factory,
                claimed.job_id,
                task_id,
                code,
                "Training stopped because its configuration, data, or artifact failed validation.",
            )
    except SoftTimeLimitExceeded:
        if claimed is not None:
            _finish_failed(
                factory,
                claimed.job_id,
                task_id,
                "training_time_limit",
                "The training time limit was reached.",
            )
            if artifact_key is not None:
                _remove_training_artifact(settings, artifact_key)
    except (StorageSpaceLow, StorageUnavailable, OSError, ConnectionError) as exc:
        if claimed is not None:
            logger.warning(
                "Training encountered a temporary storage or I/O failure",
                extra={"exception_type": type(exc).__name__},
            )
            if artifact_key is not None:
                _remove_training_artifact(settings, artifact_key)
            _retry_or_fail(factory, claimed, task_id, settings, "storage_unavailable")
    except Exception as exc:
        if claimed is not None:
            logger.exception(
                "Unexpected training worker failure", extra={"exception_type": type(exc).__name__}
            )
            if artifact_key is not None:
                _remove_training_artifact(settings, artifact_key)
            _retry_or_fail(factory, claimed, task_id, settings, "training_error")
    finally:
        stop.set()
        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=settings.training_heartbeat_interval_seconds + 1)
        engine.dispose()


@celery_task(name="mccarthy_api.tasks.training.dispatch_queued_training_jobs")
def dispatch_queued_training_jobs() -> dict[str, int]:
    """Recover lost training leases and publish due PostgreSQL outbox rows to Redis."""
    settings = get_settings()
    engine, factory = _engine_and_factory(settings)
    try:
        now = datetime.now(UTC)
        with factory() as db:
            recovered = _reconcile_stale_jobs(db, settings, now)
            job_ids = _dispatch_due_jobs(db, settings, now)
            db.commit()
        published = failed = 0
        for job_id in job_ids:
            try:
                celery_app.send_task(
                    "mccarthy_api.tasks.training.process_training_job",
                    args=[str(job_id)],
                    queue="training",
                )
                published += 1
            except Exception as exc:
                failed += 1
                logger.warning(
                    "Queued training job could not be published",
                    extra={"exception_type": type(exc).__name__},
                )
        return {"recovered": recovered, "published": published, "publish_failed": failed}
    finally:
        engine.dispose()

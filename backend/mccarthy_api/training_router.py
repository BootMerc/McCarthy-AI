"""Owner-scoped training status, incremental logs and safe cancellation endpoints."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob, TrainingJobLog
from mccarthy_ml.algorithms import get_algorithm_catalog

router = APIRouter(prefix="/training-jobs", tags=["training"])

AlgorithmValue = str | int | float | bool | None

TrainingStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
TrainingStage = Literal[
    "queued",
    "loading",
    "preparing",
    "fitting",
    "evaluating",
    "saving",
    "completed",
    "failed",
    "cancelled",
]


class TrainingJobFeatureSetupResponse(BaseModel):
    """One selected feature's persisted preprocessing settings."""

    column: str
    missing_strategy: Literal["mean", "median", "most_frequent", "constant", "drop_rows"]
    fill_value: str
    encoding: Literal["one_hot", "ordinal"]
    ordinal_categories: list[str]


class TrainingJobExperimentSetupResponse(BaseModel):
    """Safe, owner-visible snapshot used to reopen the experiment wizard."""

    dataset_id: UUID
    dataset_name: str
    dataset_version_id: UUID
    task_type: Literal["classification", "regression"]
    target_column: str
    features: list[TrainingJobFeatureSetupResponse]
    remove_duplicates: bool
    train_percent: float
    validation_percent: float
    test_percent: float
    random_seed: int
    stratify: bool
    matrix_format: Literal["auto", "dense", "sparse"]
    algorithm_id: str
    algorithm_parameters: dict[str, AlgorithmValue]


class TrainingJobDetailResponse(BaseModel):
    """Owner-visible training state; filesystem keys stay private."""

    id: UUID
    status: TrainingStatus
    stage: TrainingStage
    algorithm_id: str
    task_type: Literal["classification", "regression"]
    matrix_format: Literal["dense", "sparse"]
    attempt_count: int
    memory_estimate_bytes: int
    memory_budget_bytes: int
    train_rows: int
    generated_feature_count: int
    cancel_requested: bool
    error_code: str | None
    result: dict[str, object] | None
    experiment_setup: TrainingJobExperimentSetupResponse | None
    artifact_available: bool
    artifact_size_bytes: int | None
    elapsed_seconds: float
    created_at: datetime
    started_at: datetime | None
    heartbeat_at: datetime | None
    completed_at: datetime | None


class TrainingJobLogItem(BaseModel):
    id: int
    stage: TrainingStage
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TrainingJobLogsResponse(BaseModel):
    items: list[TrainingJobLogItem]
    next_cursor: int


class TrainingAlgorithmParameterResponse(BaseModel):
    """One catalog-owned option that can safely be presented by the browser."""

    name: str
    kind: Literal["integer", "number", "boolean", "choice"]
    default: AlgorithmValue
    description: str
    choices: list[AlgorithmValue]
    minimum: int | float | None
    maximum: int | float | None
    nullable: bool


class TrainingAlgorithmSparseRestrictionResponse(BaseModel):
    """A catalog-owned parameter restriction for sparse matrices."""

    parameter: str
    disallowed_values: list[AlgorithmValue]
    message: str


class TrainingAlgorithmResponse(BaseModel):
    """Public estimator metadata; estimator implementation details stay private."""

    id: str
    display_name: str
    task_type: Literal["classification", "regression"]
    available: bool
    unavailable_reason: str | None
    parameters: list[TrainingAlgorithmParameterResponse]
    sparse_supported: bool
    sparse_restrictions: list[TrainingAlgorithmSparseRestrictionResponse]


class TrainingAlgorithmCatalogResponse(BaseModel):
    items: list[TrainingAlgorithmResponse]


class TrainingJobListItem(BaseModel):
    """Small owner-visible receipt for a saved training run."""

    id: UUID
    status: TrainingStatus
    task_type: Literal["classification", "regression"]
    algorithm_id: str
    matrix_format: Literal["dense", "sparse"]
    artifact_available: bool
    artifact_size_bytes: int | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class TrainingJobListResponse(BaseModel):
    items: list[TrainingJobListItem]
    total: int
    limit: int
    offset: int


class ExperimentComparisonRequest(BaseModel):
    """A bounded selection of completed experiment runs owned by one user."""

    job_ids: list[UUID] = Field(min_length=2, max_length=4)


class ExperimentComparisonContextResponse(BaseModel):
    """The evaluation conditions that must be identical across compared runs."""

    dataset_id: UUID
    dataset_name: str
    dataset_version_id: UUID
    task_type: Literal["classification", "regression"]
    target_column: str
    train_percent: float
    validation_percent: float
    test_percent: float
    random_seed: int
    stratify: bool
    remove_duplicates: bool
    drop_rows_columns: list[str]


class ExperimentComparisonPartitionResponse(BaseModel):
    """Finite, bounded metrics for one persisted evaluation partition."""

    rows: int
    metrics: dict[str, float]


class ExperimentComparisonRunResponse(BaseModel):
    """Safe per-run configuration and evaluation data; storage keys stay private."""

    id: UUID
    created_at: datetime
    completed_at: datetime
    algorithm_id: str
    algorithm_parameters: dict[str, AlgorithmValue]
    matrix_format: Literal["dense", "sparse"]
    features: list[TrainingJobFeatureSetupResponse]
    partitions: dict[str, ExperimentComparisonPartitionResponse]


class ExperimentComparisonResponse(BaseModel):
    """Comparable completed runs with the test partition designated as primary."""

    primary_partition: Literal["test"] = "test"
    context: ExperimentComparisonContextResponse
    runs: list[ExperimentComparisonRunResponse]


_CLASSIFICATION_COMPARISON_METRICS = frozenset(
    {
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
        "roc_auc",
        "roc_auc_ovr_macro",
    }
)
_REGRESSION_COMPARISON_METRICS = frozenset({"mae", "mse", "rmse", "r2"})


def _comparison_error(
    status_code: int,
    code: str,
    message: str,
    remedies: list[str],
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message, "remedies": remedies},
    )


def _drop_rows_columns(config: dict[str, object]) -> list[str]:
    """Return the sorted, pre-split row-removal feature operations for one run."""
    features = config.get("features")
    if not isinstance(features, list):
        raise _comparison_error(
            409,
            "comparison_configuration_unavailable",
            "A selected run does not contain a valid saved feature configuration.",
            ["Reopen the run and verify its saved experiment setup."],
        )
    columns = {
        feature["column"]
        for feature in features
        if isinstance(feature, dict)
        and feature.get("missing_strategy") == "drop_rows"
        and isinstance(feature.get("column"), str)
    }
    return sorted(columns)


def _comparison_context_key(job: TrainingJob) -> tuple[object, ...]:
    """Return only the shared conditions that determine comparable evaluation rows."""
    config = job.experiment_config
    return (
        job.dataset_version_id,
        job.task_type,
        config.get("target_column"),
        config.get("train_percent"),
        config.get("validation_percent"),
        config.get("test_percent"),
        config.get("random_seed"),
        config.get("stratify"),
        config.get("remove_duplicates"),
        tuple(_drop_rows_columns(config)),
    )


def _comparison_partitions(job: TrainingJob) -> dict[str, ExperimentComparisonPartitionResponse]:
    """Expose only the bounded metric payload; never return curves or sample-level data."""
    result = job.result
    if (
        not isinstance(result, dict)
        or result.get("algorithm_id") != job.algorithm_id
        or result.get("task_type") != job.task_type
    ):
        raise _comparison_error(
            409,
            "comparison_result_unavailable",
            "A selected run's evaluation metadata does not match its saved training configuration.",
            ["Select runs with complete, successfully saved evaluation results."],
        )
    raw_partitions = result.get("partitions") if isinstance(result, dict) else None
    if not isinstance(raw_partitions, dict):
        raise _comparison_error(
            409,
            "comparison_result_unavailable",
            "A selected run does not contain a valid evaluation result.",
            ["Select runs with complete, successfully saved evaluation results."],
        )

    allowed_metrics = (
        _CLASSIFICATION_COMPARISON_METRICS
        if job.task_type == "classification"
        else _REGRESSION_COMPARISON_METRICS
    )
    partitions: dict[str, ExperimentComparisonPartitionResponse] = {}
    for name in ("train", "validation", "test"):
        raw_partition = raw_partitions.get(name)
        if raw_partition is None:
            continue
        if not isinstance(raw_partition, dict):
            continue
        rows = raw_partition.get("rows")
        raw_metrics = raw_partition.get("metrics")
        if type(rows) is not int or rows < 1 or not isinstance(raw_metrics, dict):
            continue
        metrics: dict[str, float] = {}
        for metric_name, value in raw_metrics.items():
            if (
                metric_name in allowed_metrics
                and type(value) in {int, float}
                and math.isfinite(float(value))
            ):
                metrics[metric_name] = float(value)
        partitions[name] = ExperimentComparisonPartitionResponse(rows=rows, metrics=metrics)

    test_partition = partitions.get("test")
    if test_partition is None or not test_partition.metrics:
        raise _comparison_error(
            409,
            "comparison_result_unavailable",
            "A selected run is missing its primary test metrics.",
            ["Select runs with complete, successfully saved test evaluation results."],
        )
    return partitions


def _dataset_info(db: Session, job: TrainingJob, owner_id: UUID) -> tuple[UUID, str] | None:
    """Resolve the owning dataset for the version associated with this run."""
    row = db.execute(
        select(DatasetVersion.dataset_id, Dataset.name)
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(
            DatasetVersion.id == job.dataset_version_id,
            Dataset.owner_id == owner_id,
        )
    ).one_or_none()
    if row is None:
        return None
    return row[0], row[1]


def _detail(
    job: TrainingJob,
    dataset_info: tuple[UUID, str] | None = None,
) -> TrainingJobDetailResponse:
    now = datetime.now(UTC)
    end = job.completed_at or now
    elapsed = max(0.0, (end - job.started_at).total_seconds()) if job.started_at else 0.0
    experiment_setup = None
    if dataset_info is not None:
        dataset_id, dataset_name = dataset_info
        config = job.experiment_config
        experiment_setup = TrainingJobExperimentSetupResponse(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            dataset_version_id=job.dataset_version_id,
            task_type=job.task_type,
            target_column=str(config["target_column"]),
            features=config["features"],
            remove_duplicates=bool(config["remove_duplicates"]),
            train_percent=float(cast(int | float, config["train_percent"])),
            validation_percent=float(cast(int | float, config["validation_percent"])),
            test_percent=float(cast(int | float, config["test_percent"])),
            random_seed=int(cast(int, config["random_seed"])),
            stratify=bool(config["stratify"]),
            matrix_format=str(config["matrix_format"]),
            algorithm_id=job.algorithm_id,
            algorithm_parameters=job.algorithm_parameters,
        )
    return TrainingJobDetailResponse(
        id=job.id,
        status=job.status,
        stage=job.stage,
        algorithm_id=job.algorithm_id,
        task_type=job.task_type,
        matrix_format=job.matrix_format,
        attempt_count=job.attempt_count,
        memory_estimate_bytes=job.memory_estimate_bytes,
        memory_budget_bytes=job.memory_budget_bytes,
        train_rows=job.train_rows,
        generated_feature_count=job.generated_feature_count,
        cancel_requested=job.cancel_requested,
        error_code=job.error_code,
        result=job.result,
        experiment_setup=experiment_setup,
        artifact_available=job.artifact_storage_key is not None,
        artifact_size_bytes=job.artifact_size_bytes,
        elapsed_seconds=elapsed,
        created_at=job.created_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
    )


@router.get("/algorithms", response_model=TrainingAlgorithmCatalogResponse)
def list_training_algorithms(
    response: Response,
    _user: Annotated[User, Depends(get_current_user)],
) -> TrainingAlgorithmCatalogResponse:
    """Expose the executable ML catalog so the UI never duplicates estimator rules."""
    catalog = get_algorithm_catalog()
    response.headers["Cache-Control"] = "private, no-store"
    return TrainingAlgorithmCatalogResponse(
        items=[
            TrainingAlgorithmResponse(
                id=algorithm.id,
                display_name=algorithm.display_name,
                task_type=algorithm.task_type,
                available=algorithm.available,
                unavailable_reason=algorithm.unavailable_reason,
                parameters=[
                    TrainingAlgorithmParameterResponse(
                        name=parameter.name,
                        kind=parameter.kind,
                        default=parameter.default,
                        description=parameter.description,
                        choices=list(parameter.choices),
                        minimum=parameter.minimum,
                        maximum=parameter.maximum,
                        nullable=parameter.nullable,
                    )
                    for parameter in algorithm.parameters
                ],
                sparse_supported=algorithm.sparse_supported,
                sparse_restrictions=[
                    TrainingAlgorithmSparseRestrictionResponse(
                        parameter=restriction.parameter,
                        disallowed_values=list(restriction.disallowed_values),
                        message=restriction.message,
                    )
                    for restriction in algorithm.sparse_restrictions
                ],
            )
            for algorithm in catalog
        ]
    )


@router.get("", response_model=TrainingJobListResponse)
def list_training_jobs(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TrainingJobListResponse:
    """List recent training runs owned by the authenticated user."""
    owner_filter = TrainingJob.owner_id == user.id
    total = db.scalar(select(func.count()).select_from(TrainingJob).where(owner_filter))
    jobs = list(
        db.scalars(
            select(TrainingJob)
            .where(owner_filter)
            .order_by(TrainingJob.created_at.desc(), TrainingJob.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return TrainingJobListResponse(
        items=[
            TrainingJobListItem(
                id=job.id,
                status=job.status,
                task_type=job.task_type,
                algorithm_id=job.algorithm_id,
                matrix_format=job.matrix_format,
                artifact_available=job.artifact_storage_key is not None,
                artifact_size_bytes=job.artifact_size_bytes,
                created_at=job.created_at,
                started_at=job.started_at,
                completed_at=job.completed_at,
            )
            for job in jobs
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.post("/compare", response_model=ExperimentComparisonResponse)
def compare_training_jobs(
    payload: ExperimentComparisonRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ExperimentComparisonResponse:
    """Compare two to four successful runs that share the same evaluation context."""
    job_ids = payload.job_ids
    if not 2 <= len(job_ids) <= 4:
        raise _comparison_error(
            422,
            "comparison_run_count_invalid",
            "Select between two and four experiment runs to compare.",
            ["Choose at least two and no more than four runs."],
        )
    if len(job_ids) != len(set(job_ids)):
        raise _comparison_error(
            422,
            "comparison_duplicate_runs",
            "The same experiment run cannot be selected more than once.",
            ["Remove duplicate run selections and try again."],
        )

    rows = db.execute(
        select(TrainingJob, DatasetVersion.dataset_id, Dataset.name)
        .join(DatasetVersion, DatasetVersion.id == TrainingJob.dataset_version_id)
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(
            TrainingJob.owner_id == user.id,
            Dataset.owner_id == user.id,
            TrainingJob.id.in_(job_ids),
        )
    ).all()
    if len(rows) != len(job_ids):
        # Do not distinguish an unknown ID from a run belonging to another owner.
        raise HTTPException(status_code=404)

    row_by_id = {row[0].id: row for row in rows}
    selected_rows = [row_by_id[job_id] for job_id in job_ids]
    jobs = [row[0] for row in selected_rows]
    if any(job.status != "succeeded" for job in jobs):
        raise _comparison_error(
            409,
            "comparison_runs_incomplete",
            "Only successfully completed experiment runs can be compared.",
            ["Wait for training to finish, or remove runs that failed or were cancelled."],
        )

    context_labels = (
        "dataset version",
        "task type",
        "target column",
        "training split",
        "validation split",
        "test split",
        "random seed",
        "stratification setting",
        "duplicate-removal setting",
        "pre-split drop-rows columns",
    )
    reference_context = _comparison_context_key(jobs[0])
    mismatched_fields: list[str] = []
    for index, (label, value) in enumerate(zip(context_labels, reference_context, strict=True)):
        if any(_comparison_context_key(job)[index] != value for job in jobs[1:]):
            mismatched_fields.append(label)
    if mismatched_fields:
        raise _comparison_error(
            422,
            "comparison_context_mismatch",
            "The selected runs do not share the same evaluation context: "
            + ", ".join(mismatched_fields)
            + ".",
            ["Select runs trained against the same dataset version and evaluation conditions."],
        )

    first_job = jobs[0]
    first_config = first_job.experiment_config
    first_row = selected_rows[0]
    drop_rows_columns = list(cast(tuple[str, ...], reference_context[-1]))
    context = ExperimentComparisonContextResponse(
        dataset_id=first_row[1],
        dataset_name=first_row[2],
        dataset_version_id=first_job.dataset_version_id,
        task_type=first_job.task_type,
        target_column=str(first_config["target_column"]),
        train_percent=float(cast(int | float, first_config["train_percent"])),
        validation_percent=float(cast(int | float, first_config["validation_percent"])),
        test_percent=float(cast(int | float, first_config["test_percent"])),
        random_seed=int(cast(int, first_config["random_seed"])),
        stratify=bool(first_config["stratify"]),
        remove_duplicates=bool(first_config["remove_duplicates"]),
        drop_rows_columns=drop_rows_columns,
    )

    runs = [
        ExperimentComparisonRunResponse(
            id=job.id,
            created_at=job.created_at,
            completed_at=job.completed_at,
            algorithm_id=job.algorithm_id,
            algorithm_parameters=job.algorithm_parameters,
            matrix_format=job.matrix_format,
            features=[
                TrainingJobFeatureSetupResponse.model_validate(feature)
                for feature in cast(list[dict[str, object]], job.experiment_config["features"])
            ],
            partitions=_comparison_partitions(job),
        )
        for job in jobs
    ]
    response.headers["Cache-Control"] = "private, no-store"
    return ExperimentComparisonResponse(context=context, runs=runs)


@router.get("/{job_id}", response_model=TrainingJobDetailResponse)
def get_training_job(
    job_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> TrainingJobDetailResponse:
    """Return one job only when it belongs to the authenticated owner."""
    job = db.scalar(
        select(TrainingJob).where(TrainingJob.id == job_id, TrainingJob.owner_id == user.id)
    )
    if job is None:
        raise HTTPException(status_code=404)
    response.headers["Cache-Control"] = "no-store"
    return _detail(job, _dataset_info(db, job, user.id))


@router.get("/{job_id}/logs", response_model=TrainingJobLogsResponse)
def get_training_job_logs(
    job_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=250)] = 100,
) -> TrainingJobLogsResponse:
    """Return a bounded sequence after the caller's last monotonic log cursor."""
    owned = db.scalar(
        select(TrainingJob.id).where(TrainingJob.id == job_id, TrainingJob.owner_id == user.id)
    )
    if owned is None:
        raise HTTPException(status_code=404)
    entries = list(
        db.scalars(
            select(TrainingJobLog)
            .where(TrainingJobLog.job_id == job_id, TrainingJobLog.id > after)
            .order_by(TrainingJobLog.id)
            .limit(limit)
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return TrainingJobLogsResponse(
        items=[TrainingJobLogItem.model_validate(entry) for entry in entries],
        next_cursor=entries[-1].id if entries else after,
    )


@router.post("/{job_id}/cancel", response_model=TrainingJobDetailResponse)
def cancel_training_job(
    job_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> TrainingJobDetailResponse:
    """Cancel queued work immediately or request cancellation at a safe running boundary."""
    job = db.scalar(
        select(TrainingJob)
        .where(TrainingJob.id == job_id, TrainingJob.owner_id == user.id)
        .with_for_update()
    )
    if job is None:
        raise HTTPException(status_code=404)
    if job.status == "queued":
        job.status = "cancelled"
        job.stage = "cancelled"
        job.completed_at = datetime.now(UTC)
        job.error_code = None
        db.add(
            TrainingJobLog(
                job_id=job.id,
                stage="cancelled",
                message="Queued job cancelled before a worker claimed it.",
            )
        )
    elif job.status == "running" and not job.cancel_requested:
        job.cancel_requested = True
        db.add(
            TrainingJobLog(
                job_id=job.id,
                stage=job.stage,
                message="Cancellation requested; the worker will stop at its next safe boundary.",
            )
        )
    db.commit()
    db.refresh(job)
    response.headers["Cache-Control"] = "no-store"
    return _detail(job, _dataset_info(db, job, user.id))

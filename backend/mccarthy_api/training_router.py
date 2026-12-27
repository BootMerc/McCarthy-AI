"""Owner-scoped training status, incremental logs and safe cancellation endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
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

"""Authenticated dataset library, metadata and bounded source-upload endpoints."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID, uuid4

import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.core.settings import Settings, parse_memory_mb
from mccarthy_api.core.storage_accounting import owner_storage_usage_bytes
from mccarthy_api.datasets.deletion_tokens import (
    impact_fingerprint,
    issue_impact_token,
    verify_impact_token,
)
from mccarthy_api.datasets.models import (
    Dataset,
    DatasetVersion,
    IngestionJob,
    TrainingJob,
)
from mccarthy_api.datasets.preview import PreviewCell, read_parquet_preview
from mccarthy_api.datasets.storage import (
    MEBIBYTE,
    EmptyUpload,
    StorageQuotaExceeded,
    StorageSpaceLow,
    StorageUnavailable,
    StoredUpload,
    UnsupportedFileType,
    UploadTooLarge,
    remove_storage_key,
    resolve_storage_path,
    store_upload,
)
from mccarthy_api.deletion.schemas import DeploymentDeletionImpact
from mccarthy_api.deletion.service import (
    dataset_file_specs,
    deployment_deletion_impacts,
    invalidate_model_versions,
    journal_storage_files,
    storage_impact,
)
from mccarthy_api.deployments.inference_runtime import evict_cached_versions
from mccarthy_api.registry.models import Model, ModelVersion
from mccarthy_ml.algorithms import AlgorithmConfigurationError, validate_algorithm_configuration
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    ExperimentPreviewError,
    FeaturePreparation,
    PreviewLimits,
    SplitPreparation,
    build_experiment_preview,
)

router = APIRouter(prefix="/datasets", tags=["datasets"])
system_router = APIRouter(prefix="/system", tags=["system"])
INGEST_QUEUE_LOCK_ID = 1_296_255_316  # Stable PostgreSQL advisory-lock key for queue admission.
TRAINING_QUEUE_LOCK_ID = 1_296_255_317  # Separate lock for global training queue admission.
MAX_UPLOAD_FORM_FIELD_BYTES = 64 * 1024
logger = logging.getLogger("mccarthy_api.datasets")


@dataclass(frozen=True, slots=True)
class DatasetUploadForm:
    """The one file and optional display name accepted by dataset multipart routes."""

    upload: UploadFile
    name: str | None


class DatasetVersionResponse(BaseModel):
    """Public version metadata; storage keys and filesystem paths remain private."""

    id: UUID
    version_number: int
    original_filename: str
    source_format: Literal["csv", "xlsx", "xls"]
    raw_size_bytes: int
    parquet_size_bytes: int | None
    status: Literal["queued", "processing", "ready", "failed"]
    row_count: int | None
    column_count: int | None
    profile: dict[str, object] | None = None
    error_code: str | None
    created_at: datetime
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class DatasetPreviewResponse(BaseModel):
    version_id: UUID
    columns: list[str]
    rows: list[dict[str, PreviewCell]]
    total_rows: int
    returned_rows: int
    truncated: bool
    columns_truncated: bool


class ExperimentFeatureConfigurationRequest(BaseModel):
    """One selected input feature and its missing-value/encoding policy."""

    column: str = Field(min_length=1, max_length=255)
    missing_strategy: Literal["mean", "median", "most_frequent", "constant", "drop_rows"]
    fill_value: str = Field(default="0", max_length=255)
    encoding: Literal["one_hot", "ordinal"] = "one_hot"
    ordinal_categories: list[str] = Field(default_factory=list, max_length=100)

    model_config = ConfigDict(extra="forbid")


class ExperimentPreviewRequest(BaseModel):
    """Unpersisted experiment draft sent to the preparation preview."""

    task_type: Literal["classification", "regression"]
    target_column: str = Field(min_length=1, max_length=255)
    features: list[ExperimentFeatureConfigurationRequest] = Field(min_length=1, max_length=1_000)
    remove_duplicates: bool = False
    train_percent: float = Field(default=70, ge=0, le=100)
    validation_percent: float = Field(default=0, ge=0, le=100)
    test_percent: float = Field(default=30, ge=0, le=100)
    random_seed: int = Field(default=42, ge=0, le=4_294_967_295)
    stratify: bool = True
    matrix_format: Literal["auto", "dense", "sparse"] = "auto"

    model_config = ConfigDict(extra="forbid")


class TrainingJobSubmissionRequest(ExperimentPreviewRequest):
    """Reviewed preparation settings plus one catalog-owned estimator selection."""

    algorithm_id: str = Field(min_length=1, max_length=64)
    algorithm_parameters: dict[str, object] = Field(default_factory=dict)


class TrainingJobResponse(BaseModel):
    """Public durable training-job receipt; private config and storage keys stay hidden."""

    id: UUID
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    task_type: Literal["classification", "regression"]
    algorithm_id: str
    matrix_format: Literal["dense", "sparse"]
    memory_estimate_bytes: int
    memory_budget_bytes: int
    train_rows: int
    generated_feature_count: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExperimentUnseenCategoryResponse(BaseModel):
    """A category seen in a held-out partition but absent from training."""

    column: str
    partition: Literal["validation", "test"]
    count: int


class ExperimentLeakageWarningResponse(BaseModel):
    """One training-only leakage or data-quality warning."""

    code: str
    column: str
    message: str


class ExperimentPreviewResponse(BaseModel):
    """Bounded prepared-data preview and the effective resource estimates."""

    dataset_rows: int
    duplicate_rows_removed: int
    target_rows_removed: int
    drop_rows_removed: int
    usable_rows: int
    split_rows: dict[str, int]
    matrix_format: Literal["dense", "sparse"]
    matrix_shape: dict[str, list[int] | None]
    generated_feature_count: int
    training_category_counts: dict[str, int]
    unseen_categories: list[ExperimentUnseenCategoryResponse]
    memory_estimate: dict[str, int | float]
    feature_names: list[str]
    training_preview: list[list[str | int | float | bool | None]]
    leakage_warnings: list[ExperimentLeakageWarningResponse]
    split: dict[str, object]
    training_only_fit: bool
    estimator_fitted: bool


class DatasetSummaryResponse(BaseModel):
    """A dataset row shown in the user's library."""

    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
    version_count: int
    latest_version_number: int | None


class DatasetListResponse(BaseModel):
    items: list[DatasetSummaryResponse]
    total: int
    limit: int
    offset: int


class DatasetDetailResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
    versions: list[DatasetVersionResponse]


class DatasetUploadResponse(BaseModel):
    dataset: DatasetSummaryResponse
    version: DatasetVersionResponse
    message: str


class DatasetRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class DatasetLimitsResponse(BaseModel):
    max_upload_bytes: int
    max_dataset_rows: int
    max_dataset_columns: int
    max_queued_ingest_jobs: int
    storage_quota_bytes: int
    storage_used_bytes: int
    storage_remaining_bytes: int


class DatasetDeletionVersionImpact(BaseModel):
    id: UUID
    version_number: int
    original_filename: str
    status: Literal["queued", "processing", "ready", "failed"]
    job_status: Literal["queued", "running", "succeeded", "failed"] | None
    row_count: int | None
    column_count: int | None
    raw_size_bytes: int
    parquet_size_bytes: int | None


class DatasetDeletionFileKindImpact(BaseModel):
    kind: Literal["raw_upload", "parquet_snapshot", "model_artifact"]
    file_count: int
    total_bytes: int


class DatasetDeletionImpactResponse(BaseModel):
    dataset: dict[str, object]
    versions: list[DatasetDeletionVersionImpact]
    jobs: dict[str, int]
    training_jobs: dict[str, int]
    experiments: list[dict[str, object]]
    models: list[dict[str, object]]
    model_versions: list[dict[str, object]]
    deployments: list[DeploymentDeletionImpact] = Field(default_factory=list)
    files_by_kind: list[DatasetDeletionFileKindImpact]
    total_file_count: int
    total_bytes: int
    blockers: list[dict[str, object]]
    impact_token: str
    expires_at: datetime


class DatasetDeletionResponse(BaseModel):
    dataset_id: UUID
    status: Literal["deletion_queued"]
    files_queued: int
    total_bytes: int
    message: str


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


async def parse_upload_form(request: Request) -> AsyncIterator[DatasetUploadForm]:
    """Parse at most one file and one small text field; always close the spooled upload."""
    form = await request.form(
        max_files=1,
        max_fields=1,
        max_part_size=MAX_UPLOAD_FORM_FIELD_BYTES,
    )
    try:
        keys = list(form.keys())
        file_values = form.getlist("file")
        name_values = form.getlist("name")
        if (
            "file" not in keys
            or len(file_values) != 1
            or not isinstance(file_values[0], UploadFile)
            or len(name_values) > 1
            or set(keys) - {"file", "name"}
        ):
            raise _raise_error(
                400, "invalid_multipart", "Upload exactly one file and an optional dataset name."
            )
        name = name_values[0] if name_values else None
        if name is not None and not isinstance(name, str):
            raise _raise_error(400, "invalid_multipart", "The dataset name field is invalid.")
        yield DatasetUploadForm(upload=file_values[0], name=name)
    finally:
        await form.close()


def _raise_error(
    status_code: int,
    code: str,
    message: str,
    *,
    retry_after: int | None = None,
) -> HTTPException:
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
        headers=headers,
    )


def _dataset_deletion_impact(
    db: Session,
    dataset: Dataset,
    versions: list[DatasetVersion],
    jobs: list[IngestionJob],
    training_jobs: list[TrainingJob],
    model_versions: list[ModelVersion],
    models: list[Model],
    settings: Settings,
) -> DatasetDeletionImpactResponse:
    """Build the exact owner-visible cascade summary and bind a short-lived token to it."""
    job_by_version = {job.dataset_version_id: job for job in jobs}
    job_counts = {state: 0 for state in ("queued", "running", "succeeded", "failed")}
    for job in jobs:
        if job.status in job_counts:
            job_counts[job.status] += 1
    training_job_counts = {
        state: 0 for state in ("queued", "running", "succeeded", "failed", "cancelled")
    }
    for training_job in training_jobs:
        if training_job.status in training_job_counts:
            training_job_counts[training_job.status] += 1

    version_impacts = [
        DatasetDeletionVersionImpact(
            id=version.id,
            version_number=version.version_number,
            original_filename=version.original_filename,
            status=version.status,
            job_status=(
                job_by_version[version.id].status if version.id in job_by_version else None
            ),
            row_count=version.row_count,
            column_count=version.column_count,
            raw_size_bytes=version.raw_size_bytes,
            parquet_size_bytes=version.parquet_size_bytes,
        )
        for version in versions
    ]
    files = dataset_file_specs(versions, training_jobs, model_versions)
    files_by_kind_data, total_file_count, total_bytes = storage_impact(files)
    files_by_kind = [
        DatasetDeletionFileKindImpact.model_validate(item) for item in files_by_kind_data
    ]
    blockers: list[dict[str, object]] = []
    if job_counts["queued"]:
        blockers.append(
            {
                "code": "queued_ingestion_jobs",
                "count": job_counts["queued"],
                "message": "Wait for queued dataset versions to finish processing before deleting.",
            }
        )
    if job_counts["running"]:
        blockers.append(
            {
                "code": "running_ingestion_jobs",
                "count": job_counts["running"],
                "message": "Wait for active dataset processing to finish before deleting.",
            }
        )
    if training_job_counts["queued"]:
        blockers.append(
            {
                "code": "queued_training_jobs",
                "count": training_job_counts["queued"],
                "message": "Wait for queued model training jobs to finish or be cancelled before deleting.",
            }
        )
    if training_job_counts["running"]:
        blockers.append(
            {
                "code": "running_training_jobs",
                "count": training_job_counts["running"],
                "message": "Wait for active model training jobs to finish or be cancelled before deleting.",
            }
        )

    model_ids = [model.id for model in models]
    total_versions_by_model: dict[UUID, int] = {}
    if model_ids:
        total_versions_by_model = {
            model_id: int(count)
            for model_id, count in db.execute(
                select(ModelVersion.model_id, func.count(ModelVersion.id))
                .where(ModelVersion.model_id.in_(model_ids))
                .group_by(ModelVersion.model_id)
            ).all()
        }
    removed_by_model: dict[UUID, int] = {}
    for version in model_versions:
        removed_by_model[version.model_id] = removed_by_model.get(version.model_id, 0) + 1
    model_impacts = [
        {
            "id": model.id,
            "name": model.name,
            "version_count": total_versions_by_model.get(model.id, 0),
            "versions_removed": removed_by_model.get(model.id, 0),
            "versions_remaining": max(
                0,
                total_versions_by_model.get(model.id, 0) - removed_by_model.get(model.id, 0),
            ),
            "will_be_empty": (
                total_versions_by_model.get(model.id, 0) > 0
                and total_versions_by_model.get(model.id, 0) == removed_by_model.get(model.id, 0)
            ),
            "will_be_deleted": False,
        }
        for model in models
    ]
    model_names = {model.id: model.name for model in models}
    model_version_impacts = [
        {
            "id": version.id,
            "model_id": version.model_id,
            "model_name": model_names.get(version.model_id, "Model"),
            "version_number": version.version_number,
            "source_training_job_id": version.source_training_job_id,
            "task_type": version.task_type,
            "algorithm_id": version.algorithm_id,
            "artifact_size_bytes": version.artifact_size_bytes,
            "manifest_size_bytes": version.manifest_size_bytes,
            "created_at": version.created_at.isoformat(),
        }
        for version in model_versions
    ]
    deployment_impacts = deployment_deletion_impacts(
        db, owner_id=dataset.owner_id, model_versions=model_versions
    )
    experiment_impacts = [
        {
            "id": job.id,
            "status": job.status,
            "task_type": job.task_type,
            "algorithm_id": job.algorithm_id,
            "created_at": job.created_at.isoformat(),
            "will_be_deleted": True,
        }
        for job in training_jobs
    ]

    impact_data: dict[str, object] = {
        "dataset": {"id": str(dataset.id), "name": dataset.name},
        "versions": [version.model_dump(mode="json") for version in version_impacts],
        "jobs": job_counts,
        "training_jobs": training_job_counts,
        "experiments": experiment_impacts,
        "models": model_impacts,
        "model_versions": model_version_impacts,
        "deployments": deployment_impacts,
        "files_by_kind": [item.model_dump(mode="json") for item in files_by_kind],
        "total_file_count": total_file_count,
        "total_bytes": total_bytes,
        "blockers": blockers,
    }
    fingerprint = impact_fingerprint(impact_data)
    impact_token, expires_at = issue_impact_token(
        settings,
        owner_id=dataset.owner_id,
        dataset_id=dataset.id,
        fingerprint=fingerprint,
    )
    return DatasetDeletionImpactResponse(
        **impact_data,
        impact_token=impact_token,
        expires_at=expires_at,
    )


def _deletion_conflict(
    request: Request,
    impact: DatasetDeletionImpactResponse,
    *,
    code: str,
    message: str,
) -> JSONResponse:
    """Return a 409 with a fresh impact so the user can review changed state."""
    request_id = getattr(request.state, "request_id", "unknown")
    return JSONResponse(
        status_code=409,
        headers={"Cache-Control": "no-store"},
        content={
            "error": {
                "code": code,
                "message": message,
                "remedies": ["Review the updated impact before confirming again."],
                "request_id": request_id,
            },
            "impact": impact.model_dump(mode="json"),
        },
    )


def _queue_storage_purge() -> None:
    """Best-effort immediate dispatch; the scheduled journal worker remains the recovery path."""
    try:
        from mccarthy_api.celery_app import celery_app

        celery_app.send_task("mccarthy_api.tasks.storage.purge_storage_deletions", queue="ingest")
    except Exception as exc:
        logger.warning(
            "Storage purge task could not be published; the journal remains durable",
            extra={"exception_type": type(exc).__name__},
        )


def _normalise_dataset_name(value: str) -> str:
    name = value.strip()
    if not 1 <= len(name) <= 255:
        raise _raise_error(
            422,
            "invalid_dataset_name",
            "Dataset names must contain between 1 and 255 characters.",
        )
    if any(ord(character) < 32 or ord(character) == 127 for character in name):
        raise _raise_error(
            422, "invalid_dataset_name", "Dataset name contains unsupported characters."
        )
    return name


def _lock_owner(db: Session, user_id: UUID) -> None:
    """Serialize one owner's quota checks and uploads across concurrent requests."""
    owner = db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    if owner is None:
        raise HTTPException(status_code=401)


def _storage_used_bytes(db: Session, user_id: UUID) -> int:
    """Preserve the dataset router helper while delegating to shared quota accounting."""
    return owner_storage_usage_bytes(db, user_id)


def _lock_ingest_queue(db: Session, settings: Settings) -> None:
    """Atomically reserve a slot in the globally bounded PostgreSQL ingestion queue."""
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": INGEST_QUEUE_LOCK_ID})
    queued = db.scalar(
        select(func.count()).select_from(IngestionJob).where(IngestionJob.status == "queued")
    )
    if int(queued or 0) >= settings.max_queued_ingest_jobs:
        raise _raise_error(
            429,
            "queue_full",
            "The dataset processing queue is full. Try again later.",
            retry_after=30,
        )


def _lock_training_queue(db: Session, user_id: UUID, settings: Settings) -> None:
    """Serialize owner/global queue admission before inserting a durable training job."""
    _lock_owner(db, user_id)
    db.execute(
        text("SELECT pg_advisory_xact_lock(:lock_id)"),
        {"lock_id": TRAINING_QUEUE_LOCK_ID},
    )
    global_queued = db.scalar(
        select(func.count()).select_from(TrainingJob).where(TrainingJob.status == "queued")
    )
    if int(global_queued or 0) >= settings.max_queued_training_jobs:
        raise _raise_error(
            429,
            "queue_full",
            "The training queue is full. Try again later.",
            retry_after=30,
        )
    owner_queued = db.scalar(
        select(func.count())
        .select_from(TrainingJob)
        .where(TrainingJob.owner_id == user_id, TrainingJob.status == "queued")
    )
    if int(owner_queued or 0) >= settings.max_queued_jobs_per_user:
        raise _raise_error(
            429,
            "user_queue_full",
            "You already have the maximum number of queued training jobs. Try again after one finishes.",
            retry_after=30,
        )


def _dataset_summary(db: Session, dataset: Dataset) -> DatasetSummaryResponse:
    version_count, latest_version_number = db.execute(
        select(func.count(DatasetVersion.id), func.max(DatasetVersion.version_number)).where(
            DatasetVersion.dataset_id == dataset.id
        )
    ).one()
    return DatasetSummaryResponse(
        id=dataset.id,
        name=dataset.name,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        version_count=int(version_count or 0),
        latest_version_number=latest_version_number,
    )


def _upload_error(exc: Exception) -> HTTPException:
    if isinstance(exc, UnsupportedFileType):
        return _raise_error(415, "unsupported_file_type", str(exc))
    if isinstance(exc, EmptyUpload):
        return _raise_error(422, "empty_file", "The uploaded file is empty.")
    if isinstance(exc, UploadTooLarge):
        return _raise_error(413, "file_too_large", "The file exceeds the configured upload limit.")
    if isinstance(exc, StorageQuotaExceeded):
        return _raise_error(
            413, "storage_quota_exceeded", "The upload would exceed your storage quota."
        )
    if isinstance(exc, StorageSpaceLow):
        return _raise_error(507, "storage_space_low", "The storage volume is low on free space.")
    if isinstance(exc, StorageUnavailable):
        return _raise_error(
            503, "storage_unavailable", "Dataset storage is temporarily unavailable."
        )
    raise exc


def _persist_upload(
    db: Session,
    request: Request,
    user: User,
    upload: UploadFile,
    *,
    dataset: Dataset | None,
    new_dataset_name: str | None = None,
) -> DatasetUploadResponse:
    """Create the immutable upload/version/job rows and clean up the file on DB failure."""
    settings = _settings(request)
    _lock_owner(db, user.id)

    if dataset is not None:
        locked_dataset = db.scalar(
            select(Dataset)
            .where(Dataset.id == dataset.id, Dataset.owner_id == user.id)
            .with_for_update()
        )
        if locked_dataset is None:
            raise HTTPException(status_code=404)
        dataset = locked_dataset
        latest_version = db.scalar(
            select(func.max(DatasetVersion.version_number)).where(
                DatasetVersion.dataset_id == dataset.id
            )
        )
        version_number = int(latest_version or 0) + 1
    else:
        if new_dataset_name is None:
            raise RuntimeError("new datasets require a display name")
        dataset = Dataset(id=uuid4(), owner_id=user.id, name=new_dataset_name)
        version_number = 1

    _lock_ingest_queue(db, settings)
    used_bytes = _storage_used_bytes(db, user.id)
    quota_bytes = settings.user_storage_quota_mb * MEBIBYTE
    quota_remaining = quota_bytes - used_bytes

    version_id = uuid4()
    stored: StoredUpload | None = None
    try:
        stored = store_upload(
            upload,
            settings,
            owner_id=user.id,
            dataset_id=dataset.id,
            version_id=version_id,
            quota_remaining_bytes=quota_remaining,
        )
        version = DatasetVersion(
            id=version_id,
            dataset_id=dataset.id,
            version_number=version_number,
            original_filename=stored.original_filename,
            source_format=stored.source_format,
            declared_content_type=stored.declared_content_type,
            raw_storage_key=stored.storage_key,
            raw_size_bytes=stored.size_bytes,
            raw_sha256=stored.sha256,
            status="queued",
        )
        job = IngestionJob(dataset_version_id=version_id, status="queued")
        if version_number > 1:
            dataset.updated_at = datetime.now(UTC)
        db.add_all([dataset, version, job])
        db.flush()
        db.refresh(dataset)
        db.refresh(version)
        result = DatasetUploadResponse(
            dataset=_dataset_summary(db, dataset),
            version=DatasetVersionResponse.model_validate(version),
            message="The upload was saved and added to the processing queue.",
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        if stored is not None:
            remove_storage_key(settings, stored.storage_key)
        raise


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DatasetListResponse:
    """List only the authenticated owner's datasets, newest first."""
    response.headers["Cache-Control"] = "no-store"
    total = int(
        db.scalar(select(func.count()).select_from(Dataset).where(Dataset.owner_id == user.id)) or 0
    )
    datasets = list(
        db.scalars(
            select(Dataset)
            .where(Dataset.owner_id == user.id)
            .order_by(Dataset.created_at.desc(), Dataset.id)
            .limit(limit)
            .offset(offset)
        )
    )
    return DatasetListResponse(
        items=[_dataset_summary(db, dataset) for dataset in datasets],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=DatasetUploadResponse, status_code=status.HTTP_201_CREATED)
def create_dataset(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    upload_form: Annotated[DatasetUploadForm, Depends(parse_upload_form)],
) -> DatasetUploadResponse:
    """Create a dataset and its first immutable source version from one multipart upload."""
    if upload_form.name is None:
        raise _raise_error(422, "invalid_dataset_name", "A dataset name is required.")
    try:
        result = _persist_upload(
            db,
            request,
            user,
            upload_form.upload,
            dataset=None,
            new_dataset_name=_normalise_dataset_name(upload_form.name),
        )
    except (
        UnsupportedFileType,
        EmptyUpload,
        UploadTooLarge,
        StorageQuotaExceeded,
        StorageSpaceLow,
        StorageUnavailable,
    ) as exc:
        raise _upload_error(exc) from exc
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset(
    dataset_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DatasetDetailResponse:
    """Return one dataset and its version history after checking ownership."""
    dataset = db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.owner_id == user.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404)
    versions = list(
        db.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number.desc())
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return DatasetDetailResponse(
        id=dataset.id,
        name=dataset.name,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        versions=[DatasetVersionResponse.model_validate(version) for version in versions],
    )


@router.get("/{dataset_id}/versions/{version_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset_version(
    dataset_id: UUID,
    version_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> DatasetPreviewResponse:
    """Return a small, owner-scoped preview from a ready Parquet snapshot."""
    version = db.scalar(
        select(DatasetVersion)
        .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        .where(
            Dataset.id == dataset_id,
            Dataset.owner_id == user.id,
            DatasetVersion.id == version_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404)
    if version.status != "ready" or version.parquet_storage_key is None:
        raise _raise_error(
            409,
            "dataset_not_ready",
            "This dataset version is not ready for preview yet.",
        )

    settings = _settings(request)
    try:
        columns, rows = read_parquet_preview(
            settings,
            version.parquet_storage_key,
            row_limit=limit,
            column_limit=50,
        )
    except StorageUnavailable as exc:
        raise _raise_error(
            503,
            "preview_unavailable",
            "The processed dataset preview is temporarily unavailable.",
        ) from exc

    response.headers["Cache-Control"] = "no-store"
    return DatasetPreviewResponse(
        version_id=version.id,
        columns=columns,
        rows=rows,
        total_rows=version.row_count or 0,
        returned_rows=len(rows),
        truncated=(version.row_count or 0) > len(rows),
        columns_truncated=(version.column_count or 0) > len(columns),
    )


@router.post(
    "/{dataset_id}/versions/{version_id}/experiment-preview",
    response_model=ExperimentPreviewResponse,
    responses={
        409: {"description": "The selected dataset version is not ready."},
        422: {"description": "The experiment draft violates preprocessing or resource limits."},
    },
)
def preview_dataset_experiment(
    dataset_id: UUID,
    version_id: UUID,
    payload: ExperimentPreviewRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ExperimentPreviewResponse:
    """Build an owner-scoped, non-persistent preview for one ready dataset version."""
    version = db.scalar(
        select(DatasetVersion)
        .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
        .where(
            Dataset.id == dataset_id,
            Dataset.owner_id == user.id,
            DatasetVersion.id == version_id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404)
    if version.status != "ready" or version.parquet_storage_key is None:
        raise _raise_error(
            409,
            "dataset_not_ready",
            "This dataset version must finish processing before an experiment preview can be built.",
        )
    if version.row_count is None or version.column_count is None or version.profile is None:
        raise _raise_error(
            409,
            "dataset_profile_unavailable",
            "This dataset version does not have the profile required for experiment preparation.",
        )

    profile_columns = version.profile.get("columns")
    if not isinstance(profile_columns, list):
        raise _raise_error(
            409,
            "dataset_profile_unavailable",
            "This dataset version does not have a usable column profile.",
        )
    profile_by_name = {
        str(column.get("name")): column
        for column in profile_columns
        if isinstance(column, dict) and isinstance(column.get("name"), str)
    }
    requested_names = [payload.target_column, *(feature.column for feature in payload.features)]
    if len(requested_names) != len(set(requested_names)):
        raise _raise_error(
            422,
            "invalid_features",
            "Select each input column once and do not include the target as an input feature.",
        )
    if any(name not in profile_by_name for name in requested_names):
        raise _raise_error(
            422,
            "invalid_features",
            "The target or one of the selected features is not present in this dataset version.",
        )

    def is_numeric_profile_type(value: object) -> bool:
        return isinstance(value, str) and value.lower() in {
            "integer",
            "float",
            "int",
            "number",
            "numeric",
            "double",
        }

    target_profile = profile_by_name[payload.target_column]
    if payload.task_type == "regression" and not is_numeric_profile_type(
        target_profile.get("type")
    ):
        raise _raise_error(
            422, "invalid_target_type", "Regression requires a numeric target column."
        )

    feature_preparations: list[FeaturePreparation] = []
    for feature in payload.features:
        profile = profile_by_name[feature.column]
        column_type = profile.get("type")
        if column_type in {"date", "datetime"}:
            raise _raise_error(
                422,
                "unsupported_feature_type",
                f"Date/time feature {feature.column} cannot be transformed yet. Exclude it from this experiment.",
            )
        if not isinstance(column_type, str):
            raise _raise_error(
                422,
                "unsupported_feature_type",
                f"The data type for feature {feature.column} is unavailable.",
            )
        feature_preparations.append(
            FeaturePreparation(
                name=feature.column,
                kind="numeric" if is_numeric_profile_type(column_type) else "categorical",
                missing_strategy=feature.missing_strategy,
                fill_value=feature.fill_value,
                encoding=feature.encoding,
                ordinal_categories=tuple(feature.ordinal_categories),
            )
        )

    settings = _settings(request)
    if (
        version.row_count > settings.max_dataset_rows
        or len(requested_names) > settings.max_dataset_columns
    ):
        raise _raise_error(
            422,
            "dataset_limit_exceeded",
            "The dataset exceeds the configured row or column limit for experiment preparation.",
        )

    try:
        parquet_path = resolve_storage_path(settings, version.parquet_storage_key)
        if not parquet_path.is_file():
            raise StorageUnavailable("The processed dataset snapshot is unavailable.")
        parquet = pq.ParquetFile(parquet_path)
        available_columns = set(parquet.schema_arrow.names)
        if not set(requested_names).issubset(available_columns):
            raise StorageUnavailable("The processed dataset snapshot does not match its profile.")
        column_indexes = {name: index for index, name in enumerate(parquet.schema_arrow.names)}
        projected_uncompressed_bytes = sum(
            parquet.metadata.row_group(row_group_index)
            .column(column_indexes[column_name])
            .total_uncompressed_size
            for row_group_index in range(parquet.metadata.num_row_groups)
            for column_name in requested_names
        )
        source_frame_estimate = int(projected_uncompressed_bytes * settings.memory_safety_factor)
        # Reuse ADR-0009's 80% container headroom rather than consuming the full API limit.
        api_preview_budget = int(parse_memory_mb(settings.api_mem_limit) * 1024 * 1024 * 0.8)
        if source_frame_estimate > api_preview_budget:
            raise _raise_error(
                422,
                "preview_input_memory_exceeded",
                "The selected source columns are too large to prepare safely in the API memory budget.",
            )
        # Read only the target and explicitly selected input columns. The source snapshot
        # remains immutable; this preview never writes or persists a transformed dataset.
        table = pq.read_table(parquet_path, columns=requested_names)
        frame = table.to_pandas()
        del table
    except StorageUnavailable as exc:
        raise _raise_error(
            503,
            "preview_unavailable",
            "The processed dataset is temporarily unavailable for experiment preparation.",
        ) from exc
    except (OSError, pa.ArrowException) as exc:
        raise _raise_error(
            503,
            "preview_unavailable",
            "The processed dataset could not be read for experiment preparation.",
        ) from exc

    config = ExperimentPreviewConfig(
        task_type=payload.task_type,
        target_column=payload.target_column,
        features=tuple(feature_preparations),
        split=SplitPreparation(
            train_percent=payload.train_percent,
            validation_percent=payload.validation_percent,
            test_percent=payload.test_percent,
            random_seed=payload.random_seed,
            stratify=payload.stratify,
        ),
        remove_duplicates=payload.remove_duplicates,
        matrix_format=payload.matrix_format,
        limits=PreviewLimits(
            max_categories_per_feature=settings.max_categories_per_feature,
            max_generated_features=settings.max_generated_features,
            memory_budget_mb=settings.train_memory_budget_mb,
            memory_safety_factor=settings.memory_safety_factor,
        ),
    )
    try:
        result = build_experiment_preview(frame, config)
    except ExperimentPreviewError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": exc.message, "remedies": exc.remedies},
        ) from exc

    response.headers["Cache-Control"] = "no-store"
    return ExperimentPreviewResponse.model_validate(result)


@router.post(
    "/{dataset_id}/versions/{version_id}/training-jobs",
    response_model=TrainingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        409: {"description": "The selected dataset version is not ready."},
        422: {"description": "The experiment, estimator, or resource estimate is invalid."},
        429: {"description": "The per-user or global training queue is full."},
    },
)
def submit_training_job(
    dataset_id: UUID,
    version_id: UUID,
    payload: TrainingJobSubmissionRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> TrainingJobResponse:
    """Validate and persist one owner-scoped training request as a durable queue entry."""
    settings = _settings(request)

    # Use the exact same ready-snapshot, feature, split and ADR-0009 preparation gate as the
    # interactive preview. This computes estimates but never fits an estimator or persists a
    # transformed dataset.
    preview = preview_dataset_experiment(
        dataset_id=dataset_id,
        version_id=version_id,
        payload=payload,
        request=request,
        response=Response(),
        db=db,
        user=user,
    )
    try:
        spec = validate_algorithm_configuration(
            payload.algorithm_id,
            payload.task_type,
            payload.algorithm_parameters,
            matrix_format=preview.matrix_format,
        )
    except AlgorithmConfigurationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": exc.code,
                "message": exc.message,
                "remedies": [
                    "Choose an available estimator for this task and matrix format, then correct its parameters."
                ],
            },
        ) from exc

    memory_estimate_bytes = int(preview.memory_estimate["selected_bytes"])
    memory_budget_bytes = int(preview.memory_estimate["budget_bytes"])
    if (
        memory_estimate_bytes <= 0
        or memory_budget_bytes != settings.train_memory_budget_mb * MEBIBYTE
        or memory_estimate_bytes > memory_budget_bytes
    ):
        raise _raise_error(
            422,
            "memory_estimate_exceeded",
            "The estimated training matrix does not fit the configured training memory budget.",
        )

    # Persist a fully expanded, JSON-safe parameter set. Runtime-only random_state and n_jobs
    # are intentionally supplied by the future worker and can never be user-controlled.
    effective_parameters: dict[str, object] = {
        parameter.name: parameter.default for parameter in spec.parameters
    }
    effective_parameters.update(payload.algorithm_parameters)
    experiment_config = payload.model_dump(
        mode="json", exclude={"algorithm_id", "algorithm_parameters"}
    )

    try:
        _lock_training_queue(db, user.id, settings)
        version_exists = db.scalar(
            select(DatasetVersion.id)
            .join(Dataset, DatasetVersion.dataset_id == Dataset.id)
            .where(
                Dataset.id == dataset_id,
                Dataset.owner_id == user.id,
                DatasetVersion.id == version_id,
                DatasetVersion.status == "ready",
            )
            .with_for_update(of=DatasetVersion)
        )
        if version_exists is None:
            raise _raise_error(
                409,
                "dataset_not_ready",
                "The selected dataset version is no longer ready for training.",
            )

        job = TrainingJob(
            id=uuid4(),
            owner_id=user.id,
            dataset_version_id=version_id,
            status="queued",
            task_type=payload.task_type,
            algorithm_id=payload.algorithm_id,
            algorithm_parameters=effective_parameters,
            experiment_config=experiment_config,
            matrix_format=preview.matrix_format,
            memory_estimate_bytes=memory_estimate_bytes,
            memory_budget_bytes=memory_budget_bytes,
            train_rows=int(preview.split_rows["train"]),
            generated_feature_count=preview.generated_feature_count,
        )
        db.add(job)
        db.flush()
        db.refresh(job)
        db.commit()
    except Exception:
        db.rollback()
        raise

    response.headers["Cache-Control"] = "no-store"
    return TrainingJobResponse.model_validate(job)


@router.get(
    "/{dataset_id}/deletion-impact",
    response_model=DatasetDeletionImpactResponse,
)
def get_dataset_deletion_impact(
    dataset_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DatasetDeletionImpactResponse:
    """Return every dataset version, job, blocker, and stored byte affected by deletion."""
    dataset = db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.owner_id == user.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404)
    versions = list(
        db.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number)
        )
    )
    version_ids = [version.id for version in versions]
    jobs = (
        list(
            db.scalars(
                select(IngestionJob)
                .where(IngestionJob.dataset_version_id.in_(version_ids))
                .order_by(IngestionJob.created_at)
            )
        )
        if version_ids
        else []
    )
    training_jobs = (
        list(
            db.scalars(
                select(TrainingJob)
                .where(TrainingJob.dataset_version_id.in_(version_ids))
                .order_by(TrainingJob.created_at)
            )
        )
        if version_ids
        else []
    )
    model_versions = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.owner_id == user.id, ModelVersion.dataset_id == dataset.id)
            .order_by(ModelVersion.model_id, ModelVersion.version_number)
        )
    )
    model_ids = sorted({version.model_id for version in model_versions}, key=str)
    models = (
        list(
            db.scalars(
                select(Model)
                .where(Model.owner_id == user.id, Model.id.in_(model_ids))
                .order_by(Model.id)
            )
        )
        if model_ids
        else []
    )
    response.headers["Cache-Control"] = "no-store"
    return _dataset_deletion_impact(
        db, dataset, versions, jobs, training_jobs, model_versions, models, _settings(request)
    )


@router.delete(
    "/{dataset_id}",
    response_model=DatasetDeletionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        409: {
            "description": "The impact is stale or active ingestion/training jobs block deletion."
        }
    },
)
def delete_dataset(
    dataset_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    impact_token: Annotated[str, Query(min_length=1, max_length=2048)],
    cascade: Annotated[bool, Query()] = False,
) -> DatasetDeletionResponse | JSONResponse:
    """Atomically journal every source/snapshot file and cascade-delete one confirmed dataset."""
    if not cascade:
        raise _raise_error(
            400,
            "cascade_confirmation_required",
            "Dataset deletion requires explicit cascade confirmation.",
        )

    # Serialize with submissions at the owner/dataset level, then lock job rows before versions.
    # Workers claim their durable job row before touching the immutable dataset version; reversing
    # this order could deadlock a claim or terminal transition against confirmed deletion.
    _lock_owner(db, user.id)
    dataset = db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset_id, Dataset.owner_id == user.id)
        .with_for_update()
    )
    if dataset is None:
        raise HTTPException(status_code=404)
    version_ids = list(
        db.scalars(
            select(DatasetVersion.id)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number)
        )
    )
    jobs = (
        list(
            db.scalars(
                select(IngestionJob)
                .where(IngestionJob.dataset_version_id.in_(version_ids))
                .order_by(IngestionJob.created_at)
                .with_for_update()
            )
        )
        if version_ids
        else []
    )
    training_jobs = (
        list(
            db.scalars(
                select(TrainingJob)
                .where(TrainingJob.dataset_version_id.in_(version_ids))
                .order_by(TrainingJob.created_at)
                .with_for_update()
            )
        )
        if version_ids
        else []
    )
    versions = list(
        db.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number)
            .with_for_update()
        )
    )
    model_versions = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.owner_id == user.id, ModelVersion.dataset_id == dataset.id)
            .order_by(ModelVersion.model_id, ModelVersion.version_number)
            .with_for_update()
        )
    )
    model_ids = sorted({version.model_id for version in model_versions}, key=str)
    models = (
        list(
            db.scalars(
                select(Model)
                .where(Model.owner_id == user.id, Model.id.in_(model_ids))
                .order_by(Model.id)
                .with_for_update()
            )
        )
        if model_ids
        else []
    )
    settings = _settings(request)
    impact = _dataset_deletion_impact(
        db, dataset, versions, jobs, training_jobs, model_versions, models, settings
    )
    response.headers["Cache-Control"] = "no-store"

    fingerprint_data = impact.model_dump(mode="json", exclude={"impact_token", "expires_at"})
    fingerprint = impact_fingerprint(fingerprint_data)
    if not verify_impact_token(
        impact_token,
        settings,
        owner_id=user.id,
        dataset_id=dataset.id,
        fingerprint=fingerprint,
    ):
        return _deletion_conflict(
            request,
            impact,
            code="deletion_impact_stale",
            message="The deletion preview expired or the dataset changed. Review the updated impact.",
        )
    if impact.blockers:
        return _deletion_conflict(
            request,
            impact,
            code="dataset_delete_blocked",
            message="Dataset ingestion and training jobs must finish before this dataset can be deleted.",
        )

    file_specs = dataset_file_specs(versions, training_jobs, model_versions)
    invalidate_model_versions(
        db, _owner_id=user.id, _version_ids=[version.id for version in model_versions]
    )
    evict_cached_versions(
        getattr(request.app.state, "inference_runtime", None),
        [version.id for version in model_versions],
    )
    file_count = journal_storage_files(db, file_specs)
    total_bytes = impact.total_bytes
    for model in models:
        model.updated_at = datetime.now(UTC)
    for model_version in model_versions:
        db.delete(model_version)
    db.flush()
    db.delete(dataset)
    db.commit()

    _queue_storage_purge()
    return DatasetDeletionResponse(
        dataset_id=dataset_id,
        status="deletion_queued",
        files_queued=file_count,
        total_bytes=total_bytes,
        message="The dataset was deleted. Its stored files are queued for removal from active storage.",
    )


@router.patch("/{dataset_id}", response_model=DatasetDetailResponse)
def rename_dataset(
    dataset_id: UUID,
    payload: DatasetRenameRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DatasetDetailResponse:
    """Rename an owned dataset without changing its immutable versions."""
    dataset = db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset_id, Dataset.owner_id == user.id)
        .with_for_update()
    )
    if dataset is None:
        raise HTTPException(status_code=404)
    dataset.name = _normalise_dataset_name(payload.name)
    dataset.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(dataset)
    versions = list(
        db.scalars(
            select(DatasetVersion)
            .where(DatasetVersion.dataset_id == dataset.id)
            .order_by(DatasetVersion.version_number.desc())
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return DatasetDetailResponse(
        id=dataset.id,
        name=dataset.name,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
        versions=[DatasetVersionResponse.model_validate(version) for version in versions],
    )


@router.post(
    "/{dataset_id}/versions",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_dataset_version(
    dataset_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    upload_form: Annotated[DatasetUploadForm, Depends(parse_upload_form)],
) -> DatasetUploadResponse:
    """Add a new immutable version to an owned dataset."""
    dataset = db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.owner_id == user.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404)
    if upload_form.name is not None:
        raise _raise_error(400, "invalid_multipart", "Version uploads must contain only a file.")
    try:
        result = _persist_upload(db, request, user, upload_form.upload, dataset=dataset)
    except (
        UnsupportedFileType,
        EmptyUpload,
        UploadTooLarge,
        StorageQuotaExceeded,
        StorageSpaceLow,
        StorageUnavailable,
    ) as exc:
        raise _upload_error(exc) from exc
    response.headers["Cache-Control"] = "no-store"
    return result


@system_router.get("/limits", response_model=DatasetLimitsResponse)
def get_dataset_limits(
    response: Response,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DatasetLimitsResponse:
    """Expose effective non-secret dataset and storage limits for the authenticated owner."""
    settings = _settings(request)
    quota_bytes = settings.user_storage_quota_mb * MEBIBYTE
    used_bytes = _storage_used_bytes(db, user.id)
    response.headers["Cache-Control"] = "no-store"
    return DatasetLimitsResponse(
        max_upload_bytes=settings.max_upload_mb * MEBIBYTE,
        max_dataset_rows=settings.max_dataset_rows,
        max_dataset_columns=settings.max_dataset_columns,
        max_queued_ingest_jobs=settings.max_queued_ingest_jobs,
        storage_quota_bytes=quota_bytes,
        storage_used_bytes=used_bytes,
        storage_remaining_bytes=max(0, quota_bytes - used_bytes),
    )

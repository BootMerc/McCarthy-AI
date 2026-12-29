"""Authenticated owner-scoped model registry metadata and registration endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.types import Receive, Scope, Send

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import (
    StorageQuotaExceeded,
    StorageSpaceLow,
    StorageUnavailable,
)
from mccarthy_api.registry.bundles import ModelBundleError, create_model_bundle
from mccarthy_api.registry.models import Model, ModelVersion
from mccarthy_api.registry.service import RegistryError, register_model_version, update_model
from mccarthy_ml.artifacts import ModelArtifactError

router = APIRouter(prefix="/models", tags=["models"])


class _TemporaryBundleFileResponse(FileResponse):
    """Remove a generated archive when streaming finishes or is interrupted."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            Path(self.path).unlink(missing_ok=True)


class ModelCreateRequest(BaseModel):
    """Create a logical model and register its first successful training run."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    source_training_job_id: UUID

    model_config = ConfigDict(extra="forbid")


class ModelVersionCreateRequest(BaseModel):
    """Register another successful training run as the next model version."""

    source_training_job_id: UUID

    model_config = ConfigDict(extra="forbid")


class ModelUpdateRequest(BaseModel):
    """Change model-level display metadata without modifying registered versions."""

    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)

    model_config = ConfigDict(extra="forbid")


class ModelSummaryResponse(BaseModel):
    """Owner-visible logical model metadata and version-count summary."""

    id: UUID
    name: str
    description: str | None
    created_at: str
    updated_at: str
    version_count: int
    latest_version_number: int | None


class ModelListResponse(BaseModel):
    items: list[ModelSummaryResponse]
    total: int
    limit: int
    offset: int


class ModelVersionResponse(BaseModel):
    """Immutable version metadata; private storage keys and filesystem paths are omitted."""

    id: UUID
    model_id: UUID
    version_number: int
    source_training_job_id: UUID
    dataset_id: UUID
    dataset_version_id: UUID
    dataset_name: str
    dataset_version_number: int
    task_type: str
    algorithm_id: str
    matrix_format: str
    algorithm_parameters: dict[str, object]
    experiment_config: dict[str, object]
    evaluation_snapshot: dict[str, object]
    artifact_size_bytes: int
    artifact_sha256: str
    manifest_size_bytes: int
    manifest_metadata: dict[str, object]
    created_at: str


class ModelRegistrationResponse(BaseModel):
    model: ModelSummaryResponse
    version: ModelVersionResponse


class ModelVersionListResponse(BaseModel):
    items: list[ModelVersionResponse]
    total: int
    limit: int
    offset: int


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _raise_registry_error(error: RegistryError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={
            "code": error.code,
            "message": error.message,
            "remedies": ["Review the model, training run and storage usage, then try again."],
        },
    )


def _registration_error(error: Exception) -> HTTPException:
    if isinstance(error, RegistryError):
        return _raise_registry_error(error)
    if isinstance(error, ModelArtifactError):
        if error.code == "artifact_environment_invalid":
            return HTTPException(
                status_code=503,
                detail={
                    "code": "artifact_environment_unavailable",
                    "message": "The model artifact verification environment is temporarily unavailable.",
                    "remedies": ["Retry after the model artifact environment has been restored."],
                },
            )
        return HTTPException(
            status_code=409,
            detail={
                "code": "training_artifact_invalid",
                "message": "The training artifact or its manifest failed integrity or compatibility checks.",
                "remedies": [
                    "Use a successful training run with an intact, compatible model artifact."
                ],
            },
        )
    if isinstance(error, StorageSpaceLow):
        return HTTPException(
            status_code=507,
            detail={
                "code": "storage_space_low",
                "message": "The storage volume cannot retain the required free-space reserve.",
                "remedies": ["Free storage space or increase the configured storage volume."],
            },
        )
    if isinstance(error, StorageQuotaExceeded):
        return HTTPException(
            status_code=413,
            detail={
                "code": "storage_quota_exceeded",
                "message": "Registering this model version would exceed the owner's storage quota.",
                "remedies": ["Free storage space or increase the configured owner storage quota."],
            },
        )
    if isinstance(error, StorageUnavailable):
        return HTTPException(
            status_code=503,
            detail={
                "code": "storage_unavailable",
                "message": "Model storage is temporarily unavailable.",
                "remedies": ["Retry after private storage is available."],
            },
        )
    raise error


def _summary(
    model: Model, *, version_count: int, latest_version_number: int | None
) -> ModelSummaryResponse:
    return ModelSummaryResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        created_at=model.created_at.isoformat(),
        updated_at=model.updated_at.isoformat(),
        version_count=version_count,
        latest_version_number=latest_version_number,
    )


def _version_response(version: ModelVersion) -> ModelVersionResponse:
    return ModelVersionResponse(
        id=version.id,
        model_id=version.model_id,
        version_number=version.version_number,
        source_training_job_id=version.source_training_job_id,
        dataset_id=version.dataset_id,
        dataset_version_id=version.dataset_version_id,
        dataset_name=version.dataset_name,
        dataset_version_number=version.dataset_version_number,
        task_type=version.task_type,
        algorithm_id=version.algorithm_id,
        matrix_format=version.matrix_format,
        algorithm_parameters=version.algorithm_parameters,
        experiment_config=version.experiment_config,
        evaluation_snapshot=version.evaluation_snapshot,
        artifact_size_bytes=version.artifact_size_bytes,
        artifact_sha256=version.artifact_sha256,
        manifest_size_bytes=version.manifest_size_bytes,
        manifest_metadata=version.manifest_metadata,
        created_at=version.created_at.isoformat(),
    )


def _model_summary(db: Session, model: Model) -> ModelSummaryResponse:
    count, latest = db.execute(
        select(func.count(ModelVersion.id), func.max(ModelVersion.version_number)).where(
            ModelVersion.model_id == model.id
        )
    ).one()
    return _summary(model, version_count=int(count or 0), latest_version_number=latest)


@router.post("", response_model=ModelRegistrationResponse, status_code=201)
def create_model(
    payload: ModelCreateRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ModelRegistrationResponse:
    """Create a model and its first independently stored version from a successful run."""
    try:
        model, version = register_model_version(
            db,
            _settings(request),
            owner_id=user.id,
            training_job_id=payload.source_training_job_id,
            name=payload.name,
            description=payload.description,
        )
    except (
        RegistryError,
        ModelArtifactError,
        StorageQuotaExceeded,
        StorageSpaceLow,
        StorageUnavailable,
    ) as exc:
        raise _registration_error(exc) from exc
    response.headers["Cache-Control"] = "private, no-store"
    return ModelRegistrationResponse(
        model=_model_summary(db, model), version=_version_response(version)
    )


@router.post("/{model_id}/versions", response_model=ModelRegistrationResponse, status_code=201)
def create_model_version(
    model_id: UUID,
    payload: ModelVersionCreateRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ModelRegistrationResponse:
    """Append the next immutable version to a model owned by the authenticated user."""
    try:
        model, version = register_model_version(
            db,
            _settings(request),
            owner_id=user.id,
            training_job_id=payload.source_training_job_id,
            model_id=model_id,
        )
    except (
        RegistryError,
        ModelArtifactError,
        StorageQuotaExceeded,
        StorageSpaceLow,
        StorageUnavailable,
    ) as exc:
        raise _registration_error(exc) from exc
    response.headers["Cache-Control"] = "private, no-store"
    return ModelRegistrationResponse(
        model=_model_summary(db, model), version=_version_response(version)
    )


@router.get("", response_model=ModelListResponse)
def list_models(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ModelListResponse:
    """List a bounded page of logical models owned by the authenticated user."""
    owner_filter = Model.owner_id == user.id
    total = db.scalar(select(func.count()).select_from(Model).where(owner_filter))
    models = list(
        db.scalars(
            select(Model)
            .where(owner_filter)
            .order_by(Model.updated_at.desc(), Model.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    stats: dict[UUID, tuple[int, int | None]] = {}
    if models:
        rows = db.execute(
            select(
                ModelVersion.model_id,
                func.count(ModelVersion.id),
                func.max(ModelVersion.version_number),
            )
            .where(ModelVersion.model_id.in_([model.id for model in models]))
            .group_by(ModelVersion.model_id)
        ).all()
        stats = {model_id: (int(count), latest) for model_id, count, latest in rows}
    response.headers["Cache-Control"] = "private, no-store"
    return ModelListResponse(
        items=[
            _summary(
                model,
                version_count=stats.get(model.id, (0, None))[0],
                latest_version_number=stats.get(model.id, (0, None))[1],
            )
            for model in models
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/{model_id}", response_model=ModelSummaryResponse)
def get_model(
    model_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ModelSummaryResponse:
    """Return a model summary only when its owner matches the authenticated user."""
    model = db.scalar(select(Model).where(Model.id == model_id, Model.owner_id == user.id))
    if model is None:
        raise HTTPException(status_code=404)
    response.headers["Cache-Control"] = "private, no-store"
    return _model_summary(db, model)


@router.get("/{model_id}/versions", response_model=ModelVersionListResponse)
def list_model_versions(
    model_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ModelVersionListResponse:
    """List a model's immutable version history, newest version first."""
    owned_model = db.scalar(select(Model.id).where(Model.id == model_id, Model.owner_id == user.id))
    if owned_model is None:
        raise HTTPException(status_code=404)
    version_filter = ModelVersion.model_id == model_id
    total = db.scalar(select(func.count()).select_from(ModelVersion).where(version_filter))
    versions = list(
        db.scalars(
            select(ModelVersion)
            .where(version_filter)
            .order_by(ModelVersion.version_number.desc(), ModelVersion.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return ModelVersionListResponse(
        items=[_version_response(version) for version in versions],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/{model_id}/versions/{version_id}", response_model=ModelVersionResponse)
def get_model_version(
    model_id: UUID,
    version_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ModelVersionResponse:
    """Inspect one immutable version without revealing another owner's registry data."""
    version = db.scalar(
        select(ModelVersion)
        .join(Model, Model.id == ModelVersion.model_id)
        .where(
            ModelVersion.id == version_id,
            ModelVersion.model_id == model_id,
            ModelVersion.owner_id == user.id,
            Model.owner_id == user.id,
        )
    )
    if version is None:
        raise HTTPException(status_code=404)
    response.headers["Cache-Control"] = "private, no-store"
    return _version_response(version)


@router.get(
    "/{model_id}/versions/{version_id}/bundle",
    response_class=FileResponse,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def download_model_version_bundle(
    model_id: UUID,
    version_id: UUID,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> FileResponse:
    """Download a verified, owner-scoped model bundle without exposing storage paths."""
    row = db.execute(
        select(Model, ModelVersion)
        .join(ModelVersion, ModelVersion.model_id == Model.id)
        .where(
            Model.id == model_id,
            Model.owner_id == user.id,
            ModelVersion.id == version_id,
            ModelVersion.owner_id == user.id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404)
    model, version = row

    try:
        bundle = create_model_bundle(_settings(request), model.name, version)
    except ModelBundleError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
                "remedies": ["Check the model version and its stored artifact, then try again."],
            },
        ) from exc
    except StorageSpaceLow as exc:
        raise HTTPException(
            status_code=507,
            detail={
                "code": "storage_space_low",
                "message": "The storage volume cannot retain the configured free-space reserve.",
                "remedies": ["Free storage space or increase the configured storage volume."],
            },
        ) from exc
    except StorageUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "storage_unavailable",
                "message": "Private model storage is temporarily unavailable.",
                "remedies": ["Retry after private storage is available."],
            },
        ) from exc

    return _TemporaryBundleFileResponse(
        path=bundle.path,
        media_type="application/zip",
        filename=bundle.filename,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.patch("/{model_id}", response_model=ModelSummaryResponse)
def patch_model(
    model_id: UUID,
    payload: ModelUpdateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ModelSummaryResponse:
    """Update the model name or description; registered version snapshots stay immutable."""
    supplied_fields = payload.model_fields_set
    if not supplied_fields:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "empty_model_update",
                "message": "Provide a model name or description to update.",
            },
        )
    try:
        model = update_model(
            db,
            owner_id=user.id,
            model_id=model_id,
            name=payload.name,
            description=payload.description,
            update_name="name" in supplied_fields,
            update_description="description" in supplied_fields,
        )
    except RegistryError as exc:
        raise _raise_registry_error(exc) from exc
    response.headers["Cache-Control"] = "private, no-store"
    return _model_summary(db, model)

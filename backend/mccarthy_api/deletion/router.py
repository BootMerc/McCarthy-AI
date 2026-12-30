"""Owner-scoped confirmed deletion APIs for experiment runs and model resources."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.deletion_tokens import (
    impact_fingerprint,
    issue_resource_impact_token,
    verify_resource_impact_token,
)
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob
from mccarthy_api.deletion.schemas import (
    ResourceDeletionImpactResponse,
    ResourceDeletionResponse,
)
from mccarthy_api.deletion.service import (
    StorageFile,
    deployment_deletion_impacts,
    invalidate_model_versions,
    journal_storage_files,
    model_version_file_specs,
    storage_impact,
    training_job_file_specs,
)
from mccarthy_api.deployments.inference_runtime import evict_cached_versions
from mccarthy_api.registry.models import Model, ModelVersion

experiment_router = APIRouter(prefix="/experiments", tags=["deletion"])
model_deletion_router = APIRouter(prefix="/models", tags=["deletion"])
logger = logging.getLogger("mccarthy_api.deletion")


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _lock_owner(db: Session, owner_id: UUID) -> None:
    if db.scalar(select(User.id).where(User.id == owner_id).with_for_update()) is None:
        raise HTTPException(status_code=401)


def _models_for_versions(db: Session, owner_id: UUID, versions: list[ModelVersion]) -> list[Model]:
    model_ids = sorted({version.model_id for version in versions}, key=str)
    if not model_ids:
        return []
    return list(
        db.scalars(
            select(Model)
            .where(Model.owner_id == owner_id, Model.id.in_(model_ids))
            .order_by(Model.id)
        )
    )


def _model_impacts(
    db: Session, models: list[Model], removed_versions: list[ModelVersion]
) -> list[dict[str, object]]:
    if not models:
        return []
    model_ids = [model.id for model in models]
    counts = dict(
        db.execute(
            select(ModelVersion.model_id, func.count(ModelVersion.id))
            .where(ModelVersion.model_id.in_(model_ids))
            .group_by(ModelVersion.model_id)
        ).all()
    )
    removed: dict[UUID, int] = {}
    for version in removed_versions:
        removed[version.model_id] = removed.get(version.model_id, 0) + 1
    result: list[dict[str, object]] = []
    for model in models:
        version_count = int(counts.get(model.id, 0))
        removing = removed.get(model.id, 0)
        result.append(
            {
                "id": model.id,
                "name": model.name,
                "version_count": version_count,
                "versions_removed": removing,
                "versions_remaining": max(0, version_count - removing),
                "will_be_empty": version_count > 0 and version_count == removing,
                "will_be_deleted": False,
            }
        )
    return result


def _version_impacts(versions: list[ModelVersion], models: list[Model]) -> list[dict[str, object]]:
    model_names = {model.id: model.name for model in models}
    return [
        {
            "id": version.id,
            "model_id": version.model_id,
            "model_name": model_names.get(version.model_id, "Model"),
            "version_number": version.version_number,
            "source_training_job_id": version.source_training_job_id,
            "dataset_id": version.dataset_id,
            "dataset_version_id": version.dataset_version_id,
            "task_type": version.task_type,
            "algorithm_id": version.algorithm_id,
            "artifact_size_bytes": version.artifact_size_bytes,
            "manifest_size_bytes": version.manifest_size_bytes,
            "created_at": version.created_at.isoformat(),
        }
        for version in versions
    ]


def _resource_impact(
    *,
    settings: Settings,
    owner_id: UUID,
    resource_type: Literal["experiment", "model", "model_version"],
    resource_id: UUID,
    resource: dict[str, object],
    files: list[StorageFile],
    experiments: list[dict[str, object]] | None = None,
    models: list[dict[str, object]] | None = None,
    model_versions: list[dict[str, object]] | None = None,
    deployments: list[dict[str, object]] | None = None,
    dataset: dict[str, object] | None = None,
    blockers: list[dict[str, object]] | None = None,
) -> ResourceDeletionImpactResponse:
    files_by_kind, total_file_count, total_bytes = storage_impact(files)
    impact_data: dict[str, object] = {
        "resource_type": resource_type,
        "resource": resource,
        "dataset": dataset,
        "experiments": experiments or [],
        "models": models or [],
        "model_versions": model_versions or [],
        "deployments": deployments or [],
        "files_by_kind": files_by_kind,
        "total_file_count": total_file_count,
        "total_bytes": total_bytes,
        "blockers": blockers or [],
    }
    token, expires_at = issue_resource_impact_token(
        settings,
        owner_id=owner_id,
        resource_type=resource_type,
        resource_id=resource_id,
        fingerprint=impact_fingerprint(impact_data),
    )
    return ResourceDeletionImpactResponse(**impact_data, impact_token=token, expires_at=expires_at)


def _deletion_conflict(
    request: Request, impact: ResourceDeletionImpactResponse, *, code: str, message: str
) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        headers={"Cache-Control": "no-store"},
        content={
            "error": {
                "code": code,
                "message": message,
                "remedies": ["Review the updated impact before confirming again."],
                "request_id": getattr(request.state, "request_id", "unknown"),
            },
            "impact": impact.model_dump(mode="json"),
        },
    )


def _impact_fingerprint(impact: ResourceDeletionImpactResponse) -> str:
    return impact_fingerprint(
        impact.model_dump(mode="json", exclude={"impact_token", "expires_at"})
    )


def _verify_token(
    token: str,
    settings: Settings,
    impact: ResourceDeletionImpactResponse,
    *,
    owner_id: UUID,
    resource_id: UUID,
) -> bool:
    return verify_resource_impact_token(
        token,
        settings,
        owner_id=owner_id,
        resource_type=impact.resource_type,
        resource_id=resource_id,
        fingerprint=_impact_fingerprint(impact),
    )


def _queue_storage_purge() -> None:
    try:
        from mccarthy_api.celery_app import celery_app

        celery_app.send_task("mccarthy_api.tasks.storage.purge_storage_deletions", queue="ingest")
    except Exception as exc:
        logger.warning(
            "Storage purge task could not be published; the journal remains durable",
            extra={"exception_type": type(exc).__name__},
        )


def _experiment_deletion_impact(
    db: Session, job: TrainingJob, settings: Settings
) -> ResourceDeletionImpactResponse:
    versions = list(
        db.scalars(
            select(ModelVersion)
            .where(
                ModelVersion.owner_id == job.owner_id, ModelVersion.source_training_job_id == job.id
            )
            .order_by(ModelVersion.model_id, ModelVersion.version_number)
        )
    )
    models = _models_for_versions(db, job.owner_id, versions)
    dataset_row = db.execute(
        select(Dataset, DatasetVersion)
        .join(DatasetVersion, DatasetVersion.dataset_id == Dataset.id)
        .where(DatasetVersion.id == job.dataset_version_id, Dataset.owner_id == job.owner_id)
    ).one_or_none()
    dataset = (
        {
            "id": dataset_row[0].id,
            "name": dataset_row[0].name,
            "version_id": dataset_row[1].id,
            "version_number": dataset_row[1].version_number,
        }
        if dataset_row is not None
        else None
    )
    blockers: list[dict[str, object]] = []
    if job.status == "queued":
        blockers.append(
            {
                "code": "queued_training_job",
                "count": 1,
                "message": "Wait for the queued experiment to start or cancel it before deleting.",
            }
        )
    elif job.status == "running":
        blockers.append(
            {
                "code": "running_training_job",
                "count": 1,
                "message": "Wait for active model training to finish or cancel it before deleting.",
            }
        )
    experiments = [
        {
            "id": job.id,
            "status": job.status,
            "task_type": job.task_type,
            "algorithm_id": job.algorithm_id,
            "created_at": job.created_at.isoformat(),
            "will_be_deleted": True,
        }
    ]
    return _resource_impact(
        settings=settings,
        owner_id=job.owner_id,
        resource_type="experiment",
        resource_id=job.id,
        resource={
            "id": job.id,
            "status": job.status,
            "algorithm_id": job.algorithm_id,
            "task_type": job.task_type,
            "created_at": job.created_at.isoformat(),
        },
        files=training_job_file_specs([job])
        + [item for version in versions for item in model_version_file_specs(version)],
        experiments=experiments,
        models=_model_impacts(db, models, versions),
        model_versions=_version_impacts(versions, models),
        deployments=deployment_deletion_impacts(db, owner_id=job.owner_id, model_versions=versions),
        dataset=dataset,
        blockers=blockers,
    )


@experiment_router.get("/{job_id}/deletion-impact", response_model=ResourceDeletionImpactResponse)
def get_experiment_deletion_impact(
    job_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    request: Request,
) -> ResourceDeletionImpactResponse:
    job = db.scalar(
        select(TrainingJob).where(TrainingJob.id == job_id, TrainingJob.owner_id == user.id)
    )
    if job is None:
        raise HTTPException(status_code=404)
    response.headers["Cache-Control"] = "private, no-store"
    return _experiment_deletion_impact(db, job, _settings(request))


@experiment_router.delete(
    "/{job_id}",
    response_model=ResourceDeletionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses={409: {"description": "The impact is stale or active training blocks deletion."}},
)
def delete_experiment(
    job_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    impact_token: Annotated[str, Query(min_length=1, max_length=2048)],
    cascade: Annotated[bool, Query()] = False,
) -> ResourceDeletionResponse | JSONResponse:
    if not cascade:
        raise HTTPException(
            400,
            detail={
                "code": "cascade_confirmation_required",
                "message": "Experiment deletion requires explicit cascade confirmation.",
            },
        )
    _lock_owner(db, user.id)
    job = db.scalar(
        select(TrainingJob)
        .where(TrainingJob.id == job_id, TrainingJob.owner_id == user.id)
        .with_for_update()
    )
    if job is None:
        raise HTTPException(status_code=404)
    versions = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.owner_id == user.id, ModelVersion.source_training_job_id == job.id)
            .order_by(ModelVersion.model_id, ModelVersion.version_number)
            .with_for_update()
        )
    )
    models = _models_for_versions(db, user.id, versions)
    settings = _settings(request)
    impact = _experiment_deletion_impact(db, job, settings)
    response.headers["Cache-Control"] = "no-store"
    if not _verify_token(impact_token, settings, impact, owner_id=user.id, resource_id=job.id):
        return _deletion_conflict(
            request,
            impact,
            code="deletion_impact_stale",
            message="The deletion preview expired or the experiment changed. Review the updated impact.",
        )
    if impact.blockers:
        return _deletion_conflict(
            request,
            impact,
            code="experiment_delete_blocked",
            message="The experiment is still queued or running and cannot be deleted yet.",
        )

    invalidate_model_versions(
        db, _owner_id=user.id, _version_ids=[version.id for version in versions]
    )
    evict_cached_versions(
        getattr(request.app.state, "inference_runtime", None),
        [version.id for version in versions],
    )
    files = training_job_file_specs([job]) + [
        item for version in versions for item in model_version_file_specs(version)
    ]
    files = _canonical_or_500(files)
    file_count = journal_storage_files(db, files)
    total_bytes = impact.total_bytes
    now = datetime.now(UTC)
    for model in models:
        model.updated_at = now
    for version in versions:
        db.delete(version)
    db.flush()
    db.delete(job)
    db.commit()
    _queue_storage_purge()
    return ResourceDeletionResponse(
        resource_id=job_id,
        resource_type="experiment",
        status="deletion_queued",
        files_queued=file_count,
        total_bytes=total_bytes,
        message="The experiment and its registered versions were deleted. Stored artifacts are queued for removal.",
    )


def _canonical_or_500(files: list[StorageFile]) -> list[StorageFile]:
    from mccarthy_api.deletion.service import canonical_storage_files

    try:
        return canonical_storage_files(files)
    except ValueError as exc:
        raise HTTPException(
            500,
            detail={
                "code": "storage_key_conflict",
                "message": "The deletion contains conflicting storage references.",
            },
        ) from exc


def _model_deletion_impact(
    db: Session, model: Model, versions: list[ModelVersion], settings: Settings
) -> ResourceDeletionImpactResponse:
    version_ids = {version.id for version in versions}
    source_ids = sorted({version.source_training_job_id for version in versions}, key=str)
    jobs = (
        list(
            db.scalars(
                select(TrainingJob)
                .where(TrainingJob.owner_id == model.owner_id, TrainingJob.id.in_(source_ids))
                .order_by(TrainingJob.created_at)
            )
        )
        if source_ids
        else []
    )
    experiments = [
        {
            "id": job.id,
            "status": job.status,
            "task_type": job.task_type,
            "algorithm_id": job.algorithm_id,
            "created_at": job.created_at.isoformat(),
            "will_be_deleted": False,
        }
        for job in jobs
    ]
    model_item = {
        "id": model.id,
        "name": model.name,
        "version_count": len(version_ids),
        "versions_removed": len(version_ids),
        "versions_remaining": 0,
        "will_be_empty": False,
        "will_be_deleted": True,
    }
    return _resource_impact(
        settings=settings,
        owner_id=model.owner_id,
        resource_type="model",
        resource_id=model.id,
        resource={"id": model.id, "name": model.name, "description": model.description},
        files=[item for version in versions for item in model_version_file_specs(version)],
        experiments=experiments,
        models=[model_item],
        model_versions=_version_impacts(versions, [model]),
        deployments=deployment_deletion_impacts(
            db, owner_id=model.owner_id, model_versions=versions
        ),
    )


@model_deletion_router.get(
    "/{model_id}/deletion-impact", response_model=ResourceDeletionImpactResponse
)
def get_model_deletion_impact(
    model_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ResourceDeletionImpactResponse:
    model = db.scalar(select(Model).where(Model.id == model_id, Model.owner_id == user.id))
    if model is None:
        raise HTTPException(status_code=404)
    versions = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.model_id == model.id)
            .order_by(ModelVersion.version_number)
            .execution_options(populate_existing=True)
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return _model_deletion_impact(db, model, versions, _settings(request))


@model_deletion_router.delete(
    "/{model_id}",
    response_model=ResourceDeletionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def delete_model(
    model_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    impact_token: Annotated[str, Query(min_length=1, max_length=2048)],
    cascade: Annotated[bool, Query()] = False,
) -> ResourceDeletionResponse | JSONResponse:
    if not cascade:
        raise HTTPException(
            400,
            detail={
                "code": "cascade_confirmation_required",
                "message": "Model deletion requires explicit cascade confirmation.",
            },
        )
    _lock_owner(db, user.id)
    model = db.scalar(
        select(Model).where(Model.id == model_id, Model.owner_id == user.id).with_for_update()
    )
    if model is None:
        raise HTTPException(status_code=404)
    versions = list(
        db.scalars(
            select(ModelVersion)
            .where(ModelVersion.model_id == model.id)
            .order_by(ModelVersion.version_number)
            .with_for_update()
        )
    )
    settings = _settings(request)
    impact = _model_deletion_impact(db, model, versions, settings)
    response.headers["Cache-Control"] = "no-store"
    if not _verify_token(impact_token, settings, impact, owner_id=user.id, resource_id=model.id):
        return _deletion_conflict(
            request,
            impact,
            code="deletion_impact_stale",
            message="The deletion preview expired or the model changed. Review the updated impact.",
        )
    invalidate_model_versions(
        db, _owner_id=user.id, _version_ids=[version.id for version in versions]
    )
    evict_cached_versions(
        getattr(request.app.state, "inference_runtime", None),
        [version.id for version in versions],
    )
    files = _canonical_or_500(
        [item for version in versions for item in model_version_file_specs(version)]
    )
    file_count = journal_storage_files(db, files)
    total_bytes = impact.total_bytes
    for version in versions:
        db.delete(version)
    db.flush()
    db.delete(model)
    db.commit()
    _queue_storage_purge()
    return ResourceDeletionResponse(
        resource_id=model_id,
        resource_type="model",
        status="deletion_queued",
        files_queued=file_count,
        total_bytes=total_bytes,
        message="The model and all its versions were deleted. Stored artifacts are queued for removal.",
    )


def _model_version_deletion_impact(
    db: Session, model: Model, version: ModelVersion, settings: Settings
) -> ResourceDeletionImpactResponse:
    version_count = int(
        db.scalar(select(func.count(ModelVersion.id)).where(ModelVersion.model_id == model.id)) or 0
    )
    source_job = db.scalar(
        select(TrainingJob).where(
            TrainingJob.id == version.source_training_job_id,
            TrainingJob.owner_id == model.owner_id,
        )
    )
    return _resource_impact(
        settings=settings,
        owner_id=model.owner_id,
        resource_type="model_version",
        resource_id=version.id,
        resource={
            "id": version.id,
            "model_id": model.id,
            "model_name": model.name,
            "version_number": version.version_number,
        },
        files=model_version_file_specs(version),
        experiments=[
            {
                "id": version.source_training_job_id,
                "status": source_job.status if source_job is not None else "unknown",
                "algorithm_id": version.algorithm_id,
                "task_type": version.task_type,
                "will_be_deleted": False,
            }
        ],
        models=[
            {
                "id": model.id,
                "name": model.name,
                "version_count": version_count,
                "versions_removed": 1,
                "versions_remaining": max(0, version_count - 1),
                "will_be_empty": version_count == 1,
                "will_be_deleted": False,
            }
        ],
        model_versions=_version_impacts([version], [model]),
        deployments=deployment_deletion_impacts(
            db, owner_id=model.owner_id, model_versions=[version]
        ),
    )


@model_deletion_router.get(
    "/{model_id}/versions/{version_id}/deletion-impact",
    response_model=ResourceDeletionImpactResponse,
)
def get_model_version_deletion_impact(
    model_id: UUID,
    version_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> ResourceDeletionImpactResponse:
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
    response.headers["Cache-Control"] = "private, no-store"
    return _model_version_deletion_impact(db, row[0], row[1], _settings(request))


@model_deletion_router.delete(
    "/{model_id}/versions/{version_id}",
    response_model=ResourceDeletionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def delete_model_version(
    model_id: UUID,
    version_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    impact_token: Annotated[str, Query(min_length=1, max_length=2048)],
    cascade: Annotated[bool, Query()] = False,
) -> ResourceDeletionResponse | JSONResponse:
    if not cascade:
        raise HTTPException(
            400,
            detail={
                "code": "cascade_confirmation_required",
                "message": "Model-version deletion requires explicit confirmation.",
            },
        )
    _lock_owner(db, user.id)
    model = db.scalar(
        select(Model).where(Model.id == model_id, Model.owner_id == user.id).with_for_update()
    )
    if model is None:
        raise HTTPException(status_code=404)
    version = db.scalar(
        select(ModelVersion)
        .where(
            ModelVersion.id == version_id,
            ModelVersion.model_id == model.id,
            ModelVersion.owner_id == user.id,
        )
        .with_for_update()
    )
    if version is None:
        raise HTTPException(status_code=404)
    settings = _settings(request)
    impact = _model_version_deletion_impact(db, model, version, settings)
    response.headers["Cache-Control"] = "no-store"
    if not _verify_token(impact_token, settings, impact, owner_id=user.id, resource_id=version.id):
        fresh = _model_version_deletion_impact(db, model, version, settings)
        return _deletion_conflict(
            request,
            fresh,
            code="deletion_impact_stale",
            message="The deletion preview expired or the model version changed. Review the updated impact.",
        )
    invalidate_model_versions(db, _owner_id=user.id, _version_ids=[version.id])
    evict_cached_versions(getattr(request.app.state, "inference_runtime", None), [version.id])
    files = _canonical_or_500(model_version_file_specs(version))
    file_count = journal_storage_files(db, files)
    total_bytes = impact.total_bytes
    model.updated_at = datetime.now(UTC)
    db.delete(version)
    db.commit()
    _queue_storage_purge()
    return ResourceDeletionResponse(
        resource_id=version_id,
        resource_type="model_version",
        status="deletion_queued",
        files_queued=file_count,
        total_bytes=total_bytes,
        message="The model version was deleted. Its stored artifact is queued for removal; the model remains.",
    )

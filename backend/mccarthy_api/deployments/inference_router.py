"""Deployment activation and API-key-authenticated one-record inference (ADR-0002)."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Annotated, Literal, NoReturn, cast
from uuid import UUID

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.core.settings import Settings
from mccarthy_api.deployments.api_key_service import authenticate_deployment_api_key
from mccarthy_api.deployments.inference_runtime import (
    ArtifactDescriptor,
    InferenceRuntime,
    InferenceRuntimeError,
    LoadedArtifact,
    PredictionResult,
    evict_cached_versions,
    validate_json_string_lengths,
)
from mccarthy_api.deployments.models import Deployment
from mccarthy_api.deployments.router import (
    DeploymentResponse,
    _deployment_response,
    _deployment_rows,
)
from mccarthy_api.registry.models import ModelVersion

lifecycle_router = APIRouter(prefix="/deployments", tags=["deployments"])
prediction_router = APIRouter(prefix="/v1/deployments", tags=["inference"])

JsonScalar = str | int | float | bool | None


class ClassScore(BaseModel):
    """One finite estimator score associated with a classifier label."""

    label: JsonScalar
    score: float


class PredictionResponse(BaseModel):
    """One prediction from an active deployment, without internal artifact metadata."""

    deployment_id: UUID
    model_version_id: UUID
    prediction: JsonScalar
    score_type: Literal["probability", "decision"] | None = None
    scores: list[ClassScore] | None = None


def _descriptor(version: ModelVersion) -> ArtifactDescriptor:
    return ArtifactDescriptor(
        model_version_id=version.id,
        artifact_storage_key=version.artifact_storage_key,
        artifact_size_bytes=version.artifact_size_bytes,
        artifact_sha256=version.artifact_sha256,
        manifest_size_bytes=version.manifest_size_bytes,
        manifest_metadata=version.manifest_metadata,
        algorithm_id=version.algorithm_id,
        task_type=version.task_type,
        matrix_format=version.matrix_format,
    )


def _runtime(request: Request) -> InferenceRuntime:
    runtime = getattr(request.app.state, "inference_runtime", None)
    if runtime is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "inference_runtime_unavailable",
                "message": "The inference runtime is not available.",
                "remedies": ["Retry the request shortly."],
            },
            headers={"Cache-Control": "no-store"},
        )
    return cast(InferenceRuntime, runtime)


def _raise_runtime_error(error: InferenceRuntimeError) -> NoReturn:
    headers = {"Cache-Control": "no-store"}
    if error.retry_after is not None:
        headers["Retry-After"] = str(error.retry_after)
    raise HTTPException(
        status_code=error.status_code,
        detail={
            "code": error.code,
            "message": error.message,
            "remedies": ["Check the request and deployment state, then retry when appropriate."],
        },
        headers=headers,
    ) from error


def _preflight_frame(loaded: LoadedArtifact) -> pd.DataFrame:
    """Build a neutral synthetic row from the verified raw input schema only."""
    row = {
        feature.name: 0.0 if feature.kind == "numeric" else "__mccarthy_activation_check__"
        for feature in loaded.input_features
    }
    return pd.DataFrame([row], columns=[feature.name for feature in loaded.input_features])


def _validate_feature_keys(payload: dict[str, object], expected: tuple[str, ...]) -> None:
    if set(payload) != set(expected):
        raise InferenceRuntimeError(
            "prediction_features_invalid",
            "The prediction record must contain exactly the model's required feature names.",
            status_code=422,
        )


def _prediction_frame(
    payload: dict[str, object], loaded: LoadedArtifact, *, maximum_string_length: int
) -> pd.DataFrame:
    """Validate a single raw record and construct the named DataFrame expected by sklearn."""
    validate_json_string_lengths(payload, maximum_length=maximum_string_length)
    expected = tuple(feature.name for feature in loaded.input_features)
    _validate_feature_keys(payload, expected)
    row: dict[str, object] = {}
    for feature in loaded.input_features:
        value = payload[feature.name]
        if value is None:
            row[feature.name] = np.nan
            continue
        if isinstance(value, (dict, list)) or not isinstance(value, (str, int, float, bool)):
            raise InferenceRuntimeError(
                "prediction_value_unsupported",
                "Prediction features must be JSON scalar values or null.",
                status_code=422,
            )
        if feature.kind == "numeric":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise InferenceRuntimeError(
                    "prediction_feature_type_invalid",
                    "A numeric model feature received a non-numeric value.",
                    status_code=422,
                )
            try:
                numeric_value = float(value)
            except (OverflowError, ValueError) as exc:
                raise InferenceRuntimeError(
                    "prediction_feature_type_invalid",
                    "A numeric model feature is outside the supported finite range.",
                    status_code=422,
                ) from exc
            if not math.isfinite(numeric_value):
                raise InferenceRuntimeError(
                    "prediction_feature_type_invalid",
                    "Numeric model features must be finite numbers or null.",
                    status_code=422,
                )
            row[feature.name] = numeric_value
        elif isinstance(value, str):
            row[feature.name] = value
        else:
            raise InferenceRuntimeError(
                "prediction_feature_type_invalid",
                "A categorical model feature received a non-string value.",
                status_code=422,
            )
    return pd.DataFrame([row], columns=list(expected))


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={
            "code": "api_key_invalid",
            "message": "A valid API key for this deployment is required.",
            "remedies": ["Send this deployment's active API key using Bearer authentication."],
        },
        headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
    )


def _bearer_token(authorization: str | None) -> str:
    if authorization is None:
        raise _unauthorized()
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.casefold() != "bearer" or not token or " " in token:
        raise _unauthorized()
    return token


def _lock_deployment_for_prediction(
    db: Session, deployment_id: UUID, owner_id: UUID
) -> tuple[Deployment, ModelVersion] | None:
    row = db.execute(
        select(Deployment, ModelVersion)
        .join(
            ModelVersion,
            (Deployment.model_version_id == ModelVersion.id)
            & (Deployment.owner_id == ModelVersion.owner_id),
        )
        .where(Deployment.id == deployment_id, Deployment.owner_id == owner_id)
        .with_for_update(read=True, of=Deployment)
    ).one_or_none()
    return (row[0], row[1]) if row is not None else None


@lifecycle_router.post("/{deployment_id}/activate", response_model=DeploymentResponse)
def activate_deployment(
    deployment_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentResponse:
    """Activate only after a verified artifact passes a synthetic schema-derived self-check."""
    runtime = _runtime(request)
    try:
        with runtime.acquire(deployment_id) as lease:
            row = db.execute(
                _deployment_rows()
                .where(Deployment.id == deployment_id, Deployment.owner_id == user.id)
                .with_for_update(of=Deployment)
            ).one_or_none()
            if row is None:
                db.rollback()
                raise HTTPException(status_code=404)
            deployment, model, version = row
            if deployment.status == "active":
                db.rollback()
                response.headers["Cache-Control"] = "private, no-store"
                return _deployment_response(deployment, model, version)

            try:
                loaded, _ = runtime.load_for_request(_descriptor(version), lease=lease)
                runtime.predict(loaded, _preflight_frame(loaded), lease=lease)
            except InferenceRuntimeError as exc:
                if exc.status_code in {409, 502}:
                    deployment.status = "failed"
                    deployment.deactivated_at = datetime.now(UTC)
                    db.commit()
                else:
                    db.rollback()
                evict_cached_versions(runtime, [version.id])
                _raise_runtime_error(exc)

            now = datetime.now(UTC)
            deployment.status = "active"
            deployment.activated_at = now
            deployment.deactivated_at = None
            deployment.updated_at = now
            db.commit()
            db.refresh(deployment)
            response.headers["Cache-Control"] = "private, no-store"
            return _deployment_response(deployment, model, version)
    except InferenceRuntimeError as exc:
        _raise_runtime_error(exc)


@lifecycle_router.post("/{deployment_id}/deactivate", response_model=DeploymentResponse)
def deactivate_deployment(
    deployment_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentResponse:
    """Mark a deployment inactive before evicting its model-version cache entry."""
    row = db.execute(
        _deployment_rows()
        .where(Deployment.id == deployment_id, Deployment.owner_id == user.id)
        .with_for_update(of=Deployment)
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404)
    deployment, model, version = row
    if deployment.status != "inactive":
        now = datetime.now(UTC)
        deployment.status = "inactive"
        deployment.deactivated_at = now
        deployment.updated_at = now
        db.commit()
    else:
        db.rollback()
    evict_cached_versions(getattr(request.app.state, "inference_runtime", None), [version.id])
    response.headers["Cache-Control"] = "private, no-store"
    return _deployment_response(deployment, model, version)


@prediction_router.post("/{deployment_id}/predict", response_model=PredictionResponse)
def predict_deployment(
    deployment_id: UUID,
    payload: dict[str, object],
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    authorization: Annotated[str | None, Header()] = None,
) -> PredictionResponse:
    """Return one prediction using only the API key scoped to this deployment."""
    token = _bearer_token(authorization)
    settings: Settings = request.app.state.settings
    key = authenticate_deployment_api_key(db, token, settings)
    if key is None or key.deployment_id != deployment_id:
        db.rollback()
        raise _unauthorized()
    owner_id = key.owner_id
    db.rollback()

    runtime = _runtime(request)
    try:
        with runtime.acquire(deployment_id) as lease:
            try:
                locked = _lock_deployment_for_prediction(db, deployment_id, owner_id)
                if locked is None:
                    db.rollback()
                    raise _unauthorized()
                deployment, version = locked
                current_key = authenticate_deployment_api_key(db, token, settings)
                if (
                    current_key is None
                    or current_key.deployment_id != deployment_id
                    or current_key.owner_id != owner_id
                ):
                    db.rollback()
                    raise _unauthorized()
                if deployment.status != "active":
                    db.rollback()
                    raise HTTPException(
                        status_code=409,
                        detail={
                            "code": "deployment_inactive",
                            "message": "The deployment is not active and cannot serve predictions.",
                            "remedies": ["Activate the deployment before sending predictions."],
                        },
                        headers={"Cache-Control": "no-store"},
                    )

                validate_json_string_lengths(
                    payload, maximum_length=settings.inference_max_string_len
                )
                loaded, _ = runtime.load_for_request(_descriptor(version), lease=lease)
                frame = _prediction_frame(
                    payload,
                    loaded,
                    maximum_string_length=settings.inference_max_string_len,
                )
                # Release the shared lifecycle lock before CPU work. Requests already admitted
                # may finish while deactivation blocks all subsequent requests.
                db.commit()
            except InferenceRuntimeError as exc:
                db.rollback()
                _raise_runtime_error(exc)
            except HTTPException:
                db.rollback()
                raise
            except Exception:
                db.rollback()
                raise

            try:
                result: PredictionResult = runtime.predict(loaded, frame, lease=lease)
            except InferenceRuntimeError as exc:
                _raise_runtime_error(exc)

            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
            scores = [ClassScore(**score) for score in result.scores] if result.scores else None
            return PredictionResponse(
                deployment_id=deployment_id,
                model_version_id=version.id,
                prediction=result.prediction,
                score_type=result.score_type,
                scores=scores,
            )
    except InferenceRuntimeError as exc:
        _raise_runtime_error(exc)


__all__ = ["lifecycle_router", "prediction_router"]

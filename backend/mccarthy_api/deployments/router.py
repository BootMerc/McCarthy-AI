"""Owner-scoped deployment creation and read APIs (ADR-0002)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.deployments.models import Deployment
from mccarthy_api.registry.models import Model, ModelVersion

router = APIRouter(prefix="/deployments", tags=["deployments"])
DeploymentStatus = Literal["inactive", "active", "failed"]


class DeploymentCreateRequest(BaseModel):
    """Create an inactive deployment for one registered immutable model version."""

    model_version_id: UUID
    name: str = Field(min_length=1, max_length=120)

    model_config = ConfigDict(extra="forbid")

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("A deployment name is required.")
        return normalized


class DeploymentResponse(BaseModel):
    """Public deployment metadata without artifact storage details or secrets."""

    id: UUID
    model_id: UUID
    model_name: str
    model_version_id: UUID
    model_version_number: int
    name: str
    status: DeploymentStatus
    created_at: datetime
    updated_at: datetime
    activated_at: datetime | None
    deactivated_at: datetime | None


class DeploymentListResponse(BaseModel):
    items: list[DeploymentResponse]
    total: int
    limit: int
    offset: int


def _deployment_response(
    deployment: Deployment, model: Model, version: ModelVersion
) -> DeploymentResponse:
    return DeploymentResponse(
        id=deployment.id,
        model_id=model.id,
        model_name=model.name,
        model_version_id=version.id,
        model_version_number=version.version_number,
        name=deployment.name,
        status=deployment.status,
        created_at=deployment.created_at,
        updated_at=deployment.updated_at,
        activated_at=deployment.activated_at,
        deactivated_at=deployment.deactivated_at,
    )


def _deployment_rows() -> Select[Deployment, Model, ModelVersion]:
    return (
        select(Deployment, Model, ModelVersion)
        .join(
            ModelVersion,
            (Deployment.model_version_id == ModelVersion.id)
            & (Deployment.owner_id == ModelVersion.owner_id),
        )
        .join(
            Model,
            (ModelVersion.model_id == Model.id) & (ModelVersion.owner_id == Model.owner_id),
        )
    )


@router.post("", response_model=DeploymentResponse, status_code=201)
def create_deployment(
    payload: DeploymentCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    response: Response,
) -> DeploymentResponse:
    """Create a deployment that remains inactive until its artifact passes preflight."""
    reference = db.execute(
        select(ModelVersion, Model)
        .join(
            Model, (ModelVersion.model_id == Model.id) & (ModelVersion.owner_id == Model.owner_id)
        )
        .where(ModelVersion.id == payload.model_version_id, ModelVersion.owner_id == user.id)
    ).one_or_none()
    if reference is None:
        raise HTTPException(status_code=404)

    version, model = reference
    deployment = Deployment(
        owner_id=user.id,
        model_version_id=version.id,
        name=payload.name,
        status="inactive",
    )
    db.add(deployment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint_name != "uq_deployments_owner_name_ci":
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "deployment_conflict",
                    "message": "The selected model version changed while the deployment was being created.",
                    "remedies": ["Refresh the model registry and try again."],
                },
            ) from exc
        raise HTTPException(
            status_code=409,
            detail={
                "code": "deployment_name_conflict",
                "message": "A deployment with this name already exists in your workspace.",
                "remedies": ["Choose a different deployment name."],
            },
        ) from exc

    response.headers["Cache-Control"] = "private, no-store"
    return _deployment_response(deployment, model, version)


@router.get("", response_model=DeploymentListResponse)
def list_deployments(
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DeploymentListResponse:
    """List a bounded page of deployments owned by the authenticated user."""
    owner_filter = Deployment.owner_id == user.id
    total = db.scalar(select(func.count()).select_from(Deployment).where(owner_filter))
    rows = db.execute(
        _deployment_rows()
        .where(owner_filter)
        .order_by(Deployment.updated_at.desc(), Deployment.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    response.headers["Cache-Control"] = "private, no-store"
    return DeploymentListResponse(
        items=[
            _deployment_response(deployment, model, version) for deployment, model, version in rows
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/{deployment_id}", response_model=DeploymentResponse)
def get_deployment(
    deployment_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentResponse:
    """Return deployment metadata only when the authenticated owner matches."""
    row = db.execute(
        _deployment_rows().where(
            Deployment.id == deployment_id,
            Deployment.owner_id == user.id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404)
    response.headers["Cache-Control"] = "private, no-store"
    deployment, model, version = row
    return _deployment_response(deployment, model, version)

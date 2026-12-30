"""Owner-scoped create, list, revoke and rotate operations for deployment API keys."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.deployments.api_key_service import api_key_status, generate_api_key
from mccarthy_api.deployments.inference_runtime import evict_cached_versions
from mccarthy_api.deployments.models import Deployment, DeploymentAPIKey, DeploymentAPIKeyEvent

router = APIRouter(
    prefix="/deployments/{deployment_id}/api-keys",
    tags=["deployment-api-keys"],
)

APIKeyStatus = Literal["active", "grace", "expired", "revoked"]
DEFAULT_API_KEY_LABEL = "Default key"


class DeploymentAPIKeyCreateRequest(BaseModel):
    """Label metadata for a newly generated deployment key."""

    label: str = Field(default=DEFAULT_API_KEY_LABEL, min_length=1, max_length=80)

    model_config = ConfigDict(extra="forbid")

    @field_validator("label")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("An API key label is required.")
        return normalized


class DeploymentAPIKeyResponse(BaseModel):
    """Safe key metadata; deliberately excludes the stored digest and plaintext token."""

    id: UUID
    label: str
    prefix: str
    status: APIKeyStatus
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    rotated_from_id: UUID | None


class DeploymentAPIKeyCreateResponse(DeploymentAPIKeyResponse):
    """The only response schema that carries a plaintext API key."""

    key: str


class DeploymentAPIKeyListResponse(BaseModel):
    items: list[DeploymentAPIKeyResponse]
    total: int
    limit: int
    offset: int


def _key_response(
    record: DeploymentAPIKey, *, now: datetime | None = None
) -> DeploymentAPIKeyResponse:
    return DeploymentAPIKeyResponse(
        id=record.id,
        label=record.label,
        prefix=record.prefix,
        status=api_key_status(record, now=now),
        created_at=record.created_at,
        expires_at=record.expires_at,
        revoked_at=record.revoked_at,
        rotated_from_id=record.rotated_from_id,
    )


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"


def _lock_owned_deployment(db: Session, deployment_id: UUID, owner_id: UUID) -> Deployment:
    """Serialize lifecycle changes and conceal deployments owned by another account."""
    deployment = db.scalar(
        select(Deployment)
        .where(Deployment.id == deployment_id, Deployment.owner_id == owner_id)
        .with_for_update()
    )
    if deployment is None:
        raise HTTPException(status_code=404)
    return deployment


def _active_key_count(db: Session, deployment_id: UUID, owner_id: UUID, *, now: datetime) -> int:
    """Count live and in-grace keys; expired and revoked records do not consume a slot."""
    total = db.scalar(
        select(func.count())
        .select_from(DeploymentAPIKey)
        .where(
            DeploymentAPIKey.deployment_id == deployment_id,
            DeploymentAPIKey.owner_id == owner_id,
            DeploymentAPIKey.revoked_at.is_(None),
            or_(DeploymentAPIKey.expires_at.is_(None), DeploymentAPIKey.expires_at > now),
        )
    )
    return int(total or 0)


def _key_not_found() -> HTTPException:
    return HTTPException(status_code=404)


def _key_limit_reached() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "api_key_limit_reached",
            "message": "This deployment has reached its active API key limit.",
            "remedies": ["Revoke an existing key before creating or rotating another key."],
        },
    )


def _key_not_active() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "code": "api_key_not_active",
            "message": "Only an active API key can be rotated.",
            "remedies": ["Select a key that has not been revoked, expired or previously rotated."],
        },
    )


@router.post("", response_model=DeploymentAPIKeyCreateResponse, status_code=201)
def create_deployment_api_key(
    deployment_id: UUID,
    payload: DeploymentAPIKeyCreateRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentAPIKeyCreateResponse:
    """Create a key and disclose its plaintext exactly once in a non-cacheable response."""
    deployment = _lock_owned_deployment(db, deployment_id, user.id)
    now = datetime.now(UTC)
    settings = request.app.state.settings
    if (
        _active_key_count(db, deployment.id, user.id, now=now)
        >= settings.api_keys_max_per_deployment
    ):
        raise _key_limit_reached()

    token, prefix, digest = generate_api_key(settings)
    record = DeploymentAPIKey(
        id=uuid4(),
        deployment_id=deployment.id,
        owner_id=user.id,
        prefix=prefix,
        key_digest=digest,
        label=payload.label,
    )
    db.add(record)
    db.flush()
    db.add(
        DeploymentAPIKeyEvent(
            id=uuid4(),
            deployment_id=deployment.id,
            owner_id=user.id,
            api_key_id=record.id,
            event_type="created",
        )
    )
    db.commit()
    db.refresh(record)
    _no_store(response)
    summary = _key_response(record, now=now).model_dump()
    return DeploymentAPIKeyCreateResponse(**summary, key=token)


@router.get("", response_model=DeploymentAPIKeyListResponse)
def list_deployment_api_keys(
    deployment_id: UUID,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DeploymentAPIKeyListResponse:
    """List bounded, secret-free key history for an owned deployment."""
    deployment = db.scalar(
        select(Deployment).where(
            Deployment.id == deployment_id,
            Deployment.owner_id == user.id,
        )
    )
    if deployment is None:
        raise HTTPException(status_code=404)

    key_filter = (
        DeploymentAPIKey.deployment_id == deployment.id,
        DeploymentAPIKey.owner_id == user.id,
    )
    total = db.scalar(select(func.count()).select_from(DeploymentAPIKey).where(*key_filter))
    records = list(
        db.scalars(
            select(DeploymentAPIKey)
            .where(*key_filter)
            .order_by(DeploymentAPIKey.created_at.desc(), DeploymentAPIKey.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    now = datetime.now(UTC)
    response.headers["Cache-Control"] = "private, no-store"
    return DeploymentAPIKeyListResponse(
        items=[_key_response(record, now=now) for record in records],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.post("/{api_key_id}/revoke", response_model=DeploymentAPIKeyResponse)
def revoke_deployment_api_key(
    deployment_id: UUID,
    api_key_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentAPIKeyResponse:
    """Revoke a key immediately; repeating the operation is safe and idempotent."""
    deployment = _lock_owned_deployment(db, deployment_id, user.id)
    record = db.scalar(
        select(DeploymentAPIKey)
        .where(
            DeploymentAPIKey.id == api_key_id,
            DeploymentAPIKey.deployment_id == deployment.id,
            DeploymentAPIKey.owner_id == user.id,
        )
        .with_for_update()
    )
    if record is None:
        raise _key_not_found()

    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        db.add(
            DeploymentAPIKeyEvent(
                id=uuid4(),
                deployment_id=deployment.id,
                owner_id=user.id,
                api_key_id=record.id,
                event_type="revoked",
            )
        )
        db.commit()
        db.refresh(record)
        evict_cached_versions(
            getattr(request.app.state, "inference_runtime", None),
            [deployment.model_version_id],
        )
    _no_store(response)
    return _key_response(record)


@router.post(
    "/{api_key_id}/rotate",
    response_model=DeploymentAPIKeyCreateResponse,
    status_code=201,
)
def rotate_deployment_api_key(
    deployment_id: UUID,
    api_key_id: UUID,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> DeploymentAPIKeyCreateResponse:
    """Issue a successor and retain or revoke the previous key according to grace settings."""
    deployment = _lock_owned_deployment(db, deployment_id, user.id)
    previous = db.scalar(
        select(DeploymentAPIKey)
        .where(
            DeploymentAPIKey.id == api_key_id,
            DeploymentAPIKey.deployment_id == deployment.id,
            DeploymentAPIKey.owner_id == user.id,
        )
        .with_for_update()
    )
    if previous is None:
        raise _key_not_found()

    now = datetime.now(UTC)
    if previous.revoked_at is not None or previous.expires_at is not None:
        raise _key_not_active()

    settings = request.app.state.settings
    grace_hours = settings.api_key_rotation_grace_hours
    if grace_hours > 0 and _active_key_count(db, deployment.id, user.id, now=now) >= (
        settings.api_keys_max_per_deployment
    ):
        raise _key_limit_reached()

    if grace_hours == 0:
        previous.revoked_at = now
        previous_expires_at = None
    else:
        previous.expires_at = now + timedelta(hours=grace_hours)
        previous_expires_at = previous.expires_at

    token, prefix, digest = generate_api_key(settings)
    successor = DeploymentAPIKey(
        id=uuid4(),
        deployment_id=deployment.id,
        owner_id=user.id,
        prefix=prefix,
        key_digest=digest,
        label=previous.label,
        rotated_from_id=previous.id,
    )
    db.add(successor)
    db.flush()
    db.add(
        DeploymentAPIKeyEvent(
            id=uuid4(),
            deployment_id=deployment.id,
            owner_id=user.id,
            api_key_id=previous.id,
            related_api_key_id=successor.id,
            event_type="rotated",
        )
    )
    db.commit()
    db.refresh(previous)
    db.refresh(successor)
    if grace_hours == 0:
        evict_cached_versions(
            getattr(request.app.state, "inference_runtime", None),
            [deployment.model_version_id],
        )
    # The successor is deliberately shown once. The old key's expiry/revocation is
    # persisted in the same transaction as its replacement.
    assert previous.expires_at == previous_expires_at
    _no_store(response)
    summary = _key_response(successor, now=now).model_dump()
    return DeploymentAPIKeyCreateResponse(**summary, key=token)

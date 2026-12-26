"""Owner-scoped training status, incremental logs and safe cancellation endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.dependencies import get_current_user
from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import get_db
from mccarthy_api.datasets.models import TrainingJob, TrainingJobLog

router = APIRouter(prefix="/training-jobs", tags=["training"])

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


class TrainingJobDetailResponse(BaseModel):
    """Owner-visible training state; internal configuration and filesystem keys stay private."""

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


def _detail(job: TrainingJob) -> TrainingJobDetailResponse:
    now = datetime.now(UTC)
    end = job.completed_at or now
    elapsed = max(0.0, (end - job.started_at).total_seconds()) if job.started_at else 0.0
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
        artifact_available=job.artifact_storage_key is not None,
        artifact_size_bytes=job.artifact_size_bytes,
        elapsed_seconds=elapsed,
        created_at=job.created_at,
        started_at=job.started_at,
        heartbeat_at=job.heartbeat_at,
        completed_at=job.completed_at,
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
    return _detail(job)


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
    return _detail(job)

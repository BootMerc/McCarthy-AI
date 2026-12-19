"""Durable dataset-ingestion tasks, dispatch, heartbeat leases and recovery."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from celery.app.task import Task  # type: ignore[import-untyped]
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.accounts.models import User
from mccarthy_api.celery_app import celery_app, celery_task
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import Settings, get_settings
from mccarthy_api.datasets.ingestion import (
    DatasetValidationError,
    LostIngestionLease,
    SnapshotResult,
    create_parquet_snapshot,
)
from mccarthy_api.datasets.models import Dataset, DatasetVersion, IngestionJob
from mccarthy_api.datasets.storage import (
    StorageSpaceLow,
    StorageUnavailable,
    remove_storage_key,
    resolve_storage_path,
)

logger = logging.getLogger("mccarthy_api.ingestion")
MAX_DISPATCH_BATCH = 20
RETRY_BASE_SECONDS = 15


@dataclass(frozen=True, slots=True)
class _ClaimedJob:
    job_id: UUID
    version_id: UUID
    owner_id: UUID
    dataset_id: UUID
    source_format: str
    raw_storage_key: str
    raw_size_bytes: int
    raw_sha256: str
    attempt_count: int


def _engine_and_factory(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    engine = create_database_engine(settings)
    return engine, create_session_factory(engine)


def _claim_job(db: Session, job_id: UUID, task_id: str) -> _ClaimedJob | None:
    """Atomically claim a queued job and move its version into processing."""
    now = datetime.now(UTC)
    claimed = db.execute(
        update(IngestionJob)
        .where(IngestionJob.id == job_id, IngestionJob.status == "queued")
        .values(
            status="running",
            attempt_count=IngestionJob.attempt_count + 1,
            celery_task_id=task_id,
            started_at=now,
            heartbeat_at=now,
            completed_at=None,
            error_code=None,
        )
        .returning(IngestionJob.dataset_version_id, IngestionJob.attempt_count)
    ).one_or_none()
    if claimed is None:
        db.rollback()
        return None

    version_id, attempt_count = claimed
    version_data = db.execute(
        select(
            DatasetVersion.id,
            DatasetVersion.dataset_id,
            DatasetVersion.source_format,
            DatasetVersion.raw_storage_key,
            DatasetVersion.raw_size_bytes,
            DatasetVersion.raw_sha256,
            Dataset.owner_id,
        )
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(DatasetVersion.id == version_id)
    ).one_or_none()
    if version_data is None:
        db.execute(
            update(IngestionJob)
            .where(IngestionJob.id == job_id, IngestionJob.celery_task_id == task_id)
            .values(status="failed", completed_at=now, error_code="version_missing")
        )
        db.commit()
        return None

    db.execute(
        update(DatasetVersion)
        .where(DatasetVersion.id == version_id)
        .values(
            status="processing",
            processing_started_at=now,
            completed_at=None,
            error_code=None,
        )
    )
    db.commit()
    return _ClaimedJob(
        job_id=job_id,
        version_id=version_data.id,
        owner_id=version_data.owner_id,
        dataset_id=version_data.dataset_id,
        source_format=version_data.source_format,
        raw_storage_key=version_data.raw_storage_key,
        raw_size_bytes=version_data.raw_size_bytes,
        raw_sha256=version_data.raw_sha256,
        attempt_count=attempt_count,
    )


def _heartbeat(factory: sessionmaker[Session], job_id: UUID, task_id: str) -> None:
    """Refresh the lease only while this Celery delivery still owns the job."""
    with factory() as db:
        updated_id = db.scalar(
            update(IngestionJob)
            .where(
                IngestionJob.id == job_id,
                IngestionJob.status == "running",
                IngestionJob.celery_task_id == task_id,
            )
            .values(heartbeat_at=datetime.now(UTC))
            .returning(IngestionJob.id)
        )
        db.commit()
        if updated_id is None:
            raise LostIngestionLease


def _job_for_lease(db: Session, job_id: UUID, task_id: str) -> IngestionJob | None:
    return db.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.id == job_id,
            IngestionJob.status == "running",
            IngestionJob.celery_task_id == task_id,
        )
        .with_for_update()
    )


def _complete_success(
    db: Session,
    claimed: _ClaimedJob,
    task_id: str,
    snapshot: SnapshotResult,
    settings: Settings,
) -> bool:
    """Persist all ready metadata only if the caller still holds the job lease."""
    owner_exists = db.scalar(select(User.id).where(User.id == claimed.owner_id).with_for_update())
    if owner_exists is None:
        db.rollback()
        return False
    job = _job_for_lease(db, claimed.job_id, task_id)
    if job is None:
        db.rollback()
        return False
    version = db.get(DatasetVersion, claimed.version_id)
    if version is None:
        db.rollback()
        return False
    now = datetime.now(UTC)
    quota_bytes = settings.user_storage_quota_mb * 1024 * 1024
    used_bytes = db.scalar(
        select(
            # Both the original upload and the derived Parquet snapshot consume storage quota.
            func.coalesce(func.sum(DatasetVersion.raw_size_bytes), 0)
            + func.coalesce(func.sum(DatasetVersion.parquet_size_bytes), 0)
        )
        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
        .where(Dataset.owner_id == claimed.owner_id)
    )
    if int(used_bytes or 0) + snapshot.size_bytes > quota_bytes:
        version.status = "failed"
        version.error_code = "storage_quota_exceeded"
        version.completed_at = now
        job.status = "failed"
        job.completed_at = now
        job.error_code = "storage_quota_exceeded"
        db.commit()
        return False
    version.status = "ready"
    version.parquet_storage_key = snapshot.storage_key
    version.parquet_size_bytes = snapshot.size_bytes
    version.row_count = snapshot.row_count
    version.column_count = snapshot.column_count
    version.profile = snapshot.profile
    version.error_code = None
    version.completed_at = now
    job.status = "succeeded"
    job.completed_at = now
    job.error_code = None
    db.commit()
    return True


def _mark_permanent_failure(
    db: Session,
    claimed: _ClaimedJob,
    task_id: str,
    error_code: str,
) -> None:
    """Mark malformed or unsupported source content as a terminal failure."""
    job = _job_for_lease(db, claimed.job_id, task_id)
    if job is None:
        db.rollback()
        return
    version = db.get(DatasetVersion, claimed.version_id)
    now = datetime.now(UTC)
    job.status = "failed"
    job.completed_at = now
    job.error_code = error_code
    if version is not None:
        version.status = "failed"
        version.error_code = error_code
        version.completed_at = now
    db.commit()


def _schedule_retry_or_fail(
    db: Session,
    claimed: _ClaimedJob,
    task_id: str,
    settings: Settings,
    error_code: str,
) -> None:
    """Persist exponential retry timing or a terminal error without exception details."""
    job = _job_for_lease(db, claimed.job_id, task_id)
    if job is None:
        db.rollback()
        return
    version = db.get(DatasetVersion, claimed.version_id)
    now = datetime.now(UTC)
    job.error_code = error_code
    if claimed.attempt_count >= settings.ingest_max_attempts:
        job.status = "failed"
        job.completed_at = now
        if version is not None:
            version.status = "failed"
            version.error_code = error_code
            version.completed_at = now
    else:
        delay = RETRY_BASE_SECONDS * (2 ** (claimed.attempt_count - 1))
        job.status = "queued"
        job.next_attempt_at = now + timedelta(seconds=delay)
        job.last_dispatched_at = None
        job.celery_task_id = None
        job.started_at = None
        job.heartbeat_at = None
        if version is not None:
            version.status = "queued"
            version.processing_started_at = None
            version.completed_at = None
            version.error_code = None
    db.commit()


def _reconcile_stale_jobs(db: Session, settings: Settings, now: datetime) -> int:
    """Requeue expired worker leases, or fail jobs that exhausted their attempts."""
    cutoff = now - timedelta(seconds=settings.ingest_stale_after_seconds)
    stale_jobs = list(
        db.scalars(
            select(IngestionJob)
            .where(
                IngestionJob.status == "running",
                or_(IngestionJob.heartbeat_at < cutoff, IngestionJob.heartbeat_at.is_(None)),
            )
            .order_by(IngestionJob.heartbeat_at)
            .limit(MAX_DISPATCH_BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for job in stale_jobs:
        version = db.get(DatasetVersion, job.dataset_version_id)
        job.error_code = "worker_lease_expired"
        if job.attempt_count >= settings.ingest_max_attempts:
            job.status = "failed"
            job.completed_at = now
            if version is not None:
                version.status = "failed"
                version.error_code = "worker_lease_expired"
                version.completed_at = now
        else:
            job.status = "queued"
            job.next_attempt_at = now
            job.last_dispatched_at = None
            job.celery_task_id = None
            job.started_at = None
            job.heartbeat_at = None
            if version is not None:
                version.status = "queued"
                version.processing_started_at = None
                version.completed_at = None
                version.error_code = None
    return len(stale_jobs)


def _dispatch_due_jobs(db: Session, settings: Settings, now: datetime) -> list[UUID]:
    """Reserve a bounded batch of due queued jobs before publishing to Redis."""
    dispatch_cutoff = now - timedelta(seconds=settings.ingest_dispatch_grace_seconds)
    jobs = list(
        db.scalars(
            select(IngestionJob)
            .where(
                IngestionJob.status == "queued",
                IngestionJob.next_attempt_at <= now,
                or_(
                    IngestionJob.last_dispatched_at.is_(None),
                    IngestionJob.last_dispatched_at <= dispatch_cutoff,
                ),
            )
            .order_by(IngestionJob.created_at, IngestionJob.id)
            .limit(MAX_DISPATCH_BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    for job in jobs:
        job.last_dispatched_at = now
    return [job.id for job in jobs]


@celery_task(name="mccarthy_api.tasks.ingest.process_dataset_version", bind=True)
def process_dataset_version(task: Task, job_id: str) -> None:
    """Claim, validate, parse, profile and snapshot one uploaded dataset version."""
    settings = get_settings()
    engine, factory = _engine_and_factory(settings)
    task_id = task.request.id or job_id
    snapshot: SnapshotResult | None = None
    snapshot_settings = settings
    claimed: _ClaimedJob | None = None
    try:
        with factory() as db:
            try:
                parsed_job_id = UUID(job_id)
            except ValueError:
                return
            task_id = task.request.id or f"local-{parsed_job_id.hex}"
            claimed = _claim_job(db, parsed_job_id, task_id)
        if claimed is None:
            return

        source_path = resolve_storage_path(settings, claimed.raw_storage_key)
        snapshot = create_parquet_snapshot(
            source_path,
            claimed.source_format,
            settings,
            owner_id=claimed.owner_id,
            dataset_id=claimed.dataset_id,
            version_id=claimed.version_id,
            expected_size_bytes=claimed.raw_size_bytes,
            expected_sha256=claimed.raw_sha256,
            heartbeat=lambda: _heartbeat(factory, claimed.job_id, task_id),
        )
        with factory() as db:
            completed = _complete_success(db, claimed, task_id, snapshot, settings)
        if not completed:
            remove_storage_key(snapshot_settings, snapshot.storage_key)
    except LostIngestionLease:
        if snapshot is not None:
            remove_storage_key(snapshot_settings, snapshot.storage_key)
    except DatasetValidationError as exc:
        if claimed is not None:
            with factory() as db:
                _mark_permanent_failure(db, claimed, task_id, exc.code)
    except (StorageSpaceLow, StorageUnavailable) as exc:
        if claimed is not None:
            logger.warning(
                "Dataset ingestion encountered a storage failure",
                extra={"exception_type": type(exc).__name__},
            )
            with factory() as db:
                _schedule_retry_or_fail(db, claimed, task_id, settings, "storage_unavailable")
    except Exception as exc:
        if snapshot is not None:
            remove_storage_key(snapshot_settings, snapshot.storage_key)
        if claimed is not None:
            logger.warning(
                "Dataset ingestion attempt failed",
                extra={"exception_type": type(exc).__name__},
            )
            try:
                with factory() as db:
                    _schedule_retry_or_fail(db, claimed, task_id, settings, "processing_error")
            except Exception as update_error:
                logger.error(
                    "Dataset ingestion state could not be updated",
                    extra={"exception_type": type(update_error).__name__},
                )
    finally:
        engine.dispose()


@celery_task(name="mccarthy_api.tasks.ingest.dispatch_queued_ingestions")
def dispatch_queued_ingestions() -> dict[str, int]:
    """Recover stale worker leases and publish due PostgreSQL jobs to the ingest queue."""
    settings = get_settings()
    engine, factory = _engine_and_factory(settings)
    try:
        now = datetime.now(UTC)
        with factory() as db:
            recovered = _reconcile_stale_jobs(db, settings, now)
            job_ids = _dispatch_due_jobs(db, settings, now)
            db.commit()

        published = 0
        failed = 0
        for job_id in job_ids:
            try:
                celery_app.send_task(
                    "mccarthy_api.tasks.ingest.process_dataset_version",
                    args=[str(job_id)],
                    queue="ingest",
                )
                published += 1
            except Exception as exc:
                failed += 1
                logger.warning(
                    "Queued dataset job could not be published",
                    extra={"exception_type": type(exc).__name__},
                )
        return {"recovered": recovered, "published": published, "publish_failed": failed}
    finally:
        engine.dispose()

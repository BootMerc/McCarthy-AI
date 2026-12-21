"""Retryable storage-deletion journal processing for the ingest worker."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.celery_app import celery_task
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import Settings, get_settings
from mccarthy_api.datasets.models import StorageDeletion
from mccarthy_api.datasets.reconcile import run_reconciliation
from mccarthy_api.datasets.storage import StorageUnavailable, remove_storage_key

logger = logging.getLogger("mccarthy_api.storage_deletion")
MAX_PURGE_BATCH = 50
PURGE_RETRY_BASE_SECONDS = 15
PURGE_RETRY_MAX_SECONDS = 3600


def process_due_storage_deletions(
    settings: Settings,
    factory: sessionmaker[Session],
    *,
    now: datetime | None = None,
    batch_size: int = MAX_PURGE_BATCH,
    remover: Callable[[Settings, str], None] = remove_storage_key,
) -> dict[str, int]:
    """Delete due journal files under row locks; a crash rolls the row back to pending."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    current_time = now or datetime.now(UTC)
    completed = retried = 0

    for _ in range(batch_size):
        with factory() as db:
            entry = db.scalar(
                select(StorageDeletion)
                .where(
                    StorageDeletion.status == "pending",
                    StorageDeletion.next_attempt_at <= current_time,
                )
                .order_by(StorageDeletion.next_attempt_at, StorageDeletion.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if entry is None:
                break

            entry.status = "processing"
            entry.attempt_count += 1
            try:
                remover(settings, entry.storage_key)
            except StorageUnavailable:
                delay = min(
                    PURGE_RETRY_MAX_SECONDS,
                    PURGE_RETRY_BASE_SECONDS * 2 ** min(entry.attempt_count - 1, 8),
                )
                entry.status = "pending"
                entry.next_attempt_at = current_time + timedelta(seconds=delay)
                entry.last_error_code = "storage_unavailable"
                retried += 1
                logger.warning("Storage deletion will be retried")
            else:
                entry.status = "done"
                entry.completed_at = current_time
                entry.last_error_code = None
                completed += 1
            db.commit()

    return {"completed": completed, "retried": retried}


@celery_task(name="mccarthy_api.tasks.storage.purge_storage_deletions")
def purge_storage_deletions() -> dict[str, int]:
    """Process one bounded batch of due storage deletion journal entries."""
    settings = get_settings()
    engine: Engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    try:
        return process_due_storage_deletions(settings, factory)
    finally:
        engine.dispose()


@celery_task(name="mccarthy_api.tasks.storage.reconcile_unreferenced_storage")
def reconcile_unreferenced_storage() -> dict[str, int]:
    """Periodically catch old files left behind by interrupted writes or legacy failures."""
    return run_reconciliation()

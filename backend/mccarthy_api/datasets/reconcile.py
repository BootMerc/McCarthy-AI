"""Remove old dataset files that are no longer referenced by PostgreSQL."""

from __future__ import annotations

import argparse
import logging
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import Settings, get_settings
from mccarthy_api.datasets.models import DatasetVersion, TrainingJob
from mccarthy_api.datasets.storage import StorageUnavailable, remove_storage_key, storage_root
from mccarthy_api.registry.models import ModelVersion

logger = logging.getLogger("mccarthy_api.storage_reconcile")
DEFAULT_GRACE_PERIOD = timedelta(hours=24)
MAX_FILES_PER_RUN = 500
RECONCILE_BATCH_SIZE = 100


def _referenced_keys(factory: sessionmaker[Session], keys: list[str]) -> set[str]:
    if not keys:
        return set()
    with factory() as db:
        raw = db.scalars(
            select(DatasetVersion.raw_storage_key).where(DatasetVersion.raw_storage_key.in_(keys))
        )
        parquet = db.scalars(
            select(DatasetVersion.parquet_storage_key).where(
                DatasetVersion.parquet_storage_key.in_(keys)
            )
        )
        artifact_candidates = {
            key.removesuffix(".manifest.json") if key.endswith(".manifest.json") else key
            for key in keys
        }
        artifacts = db.scalars(
            select(TrainingJob.artifact_storage_key).where(
                TrainingJob.artifact_storage_key.in_(artifact_candidates)
            )
        )
        artifact_keys = {key for key in artifacts if key is not None}
        model_artifacts = db.scalars(
            select(ModelVersion.artifact_storage_key).where(
                ModelVersion.artifact_storage_key.in_(artifact_candidates)
            )
        )
        model_artifact_keys = {key for key in model_artifacts if key is not None}
        return (
            set(raw)
            .union(key for key in parquet if key is not None)
            .union(artifact_keys)
            .union(f"{key}.manifest.json" for key in artifact_keys)
            .union(model_artifact_keys)
            .union(f"{key}.manifest.json" for key in model_artifact_keys)
        )


def _flush_candidates(
    factory: sessionmaker[Session],
    settings: Settings,
    candidates: list[str],
    remover: Callable[[Settings, str], None],
    *,
    remaining: int,
) -> tuple[int, int]:
    referenced = _referenced_keys(factory, candidates)
    deleted = 0
    failed = 0
    for storage_key in candidates:
        if storage_key in referenced:
            continue
        if deleted + failed >= remaining:
            break
        try:
            remover(settings, storage_key)
            deleted += 1
        except StorageUnavailable:
            failed += 1
            logger.warning("Orphaned dataset file could not be removed")
    return deleted, failed


def reconcile_unreferenced_files(
    settings: Settings,
    factory: sessionmaker[Session],
    *,
    now: datetime | None = None,
    grace_period: timedelta = DEFAULT_GRACE_PERIOD,
    max_files: int = MAX_FILES_PER_RUN,
    remover: Callable[[Settings, str], None] = remove_storage_key,
) -> dict[str, int]:
    """Delete old files absent from dataset, training-artifact and registry references."""
    if grace_period.total_seconds() < 0 or max_files < 1:
        raise ValueError("grace_period must be non-negative and max_files must be positive")

    root = storage_root(settings)
    current_time = (now or datetime.now(UTC)).timestamp()
    cutoff = current_time - grace_period.total_seconds()
    scanned = deleted = failed = 0
    candidates: list[str] = []

    def flush() -> None:
        nonlocal deleted, failed
        removed, errors = _flush_candidates(
            factory,
            settings,
            candidates,
            remover,
            remaining=max_files - deleted - failed,
        )
        deleted += removed
        failed += errors
        candidates.clear()

    for namespace in (".staging", "raw", "parquet", "artifacts", "models"):
        namespace_root = root / namespace
        if namespace_root.is_symlink() or not namespace_root.is_dir():
            continue
        for directory, directory_names, file_names in os.walk(
            namespace_root, topdown=True, followlinks=False
        ):
            current_directory = Path(directory)
            directory_names[:] = [
                name for name in directory_names if not (current_directory / name).is_symlink()
            ]
            for file_name in file_names:
                path = current_directory / file_name
                if path.is_symlink():
                    continue
                try:
                    stat = path.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not path.is_file() or stat.st_mtime > cutoff:
                    continue
                try:
                    storage_key = path.relative_to(root).as_posix()
                except ValueError:
                    continue
                scanned += 1
                candidates.append(storage_key)
                if len(candidates) >= RECONCILE_BATCH_SIZE:
                    flush()
                if scanned >= max_files:
                    break
            if scanned >= max_files:
                break
        if scanned >= max_files:
            break

    if candidates:
        flush()
    return {"scanned": scanned, "deleted": deleted, "failed": failed}


def run_reconciliation(
    settings: Settings | None = None,
    *,
    grace_period: timedelta = DEFAULT_GRACE_PERIOD,
) -> dict[str, int]:
    """Open the configured database, perform one bounded reconciliation pass, and close it."""
    active_settings = settings or get_settings()
    engine: Engine = create_database_engine(active_settings)
    factory = create_session_factory(engine)
    try:
        return reconcile_unreferenced_files(active_settings, factory, grace_period=grace_period)
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconcile old unreferenced dataset files.")
    parser.add_argument("--grace-hours", type=float, default=24.0)
    arguments = parser.parse_args()
    if arguments.grace_hours < 0:
        parser.error("--grace-hours must be non-negative")
    result = run_reconciliation(grace_period=timedelta(hours=arguments.grace_hours))
    print(
        "Storage reconciliation: "
        f"scanned={result['scanned']} deleted={result['deleted']} failed={result['failed']}"
    )


if __name__ == "__main__":
    main()

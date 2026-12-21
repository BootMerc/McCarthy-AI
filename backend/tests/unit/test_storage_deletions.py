"""The storage deletion journal retries transient failures and completes idempotently."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.models import StorageDeletion
from mccarthy_api.datasets.storage import (
    StorageUnavailable,
    remove_storage_key,
    resolve_storage_path,
)
from mccarthy_api.tasks.storage import process_due_storage_deletions


def make_settings(storage_root: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=storage_root,
        storage_min_free_mb=1,
    )


def test_storage_deletion_journal_retries_and_then_removes_file(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage")
    engine = create_engine("sqlite+pysqlite:///:memory:")
    event.listen(
        engine,
        "connect",
        lambda connection, _record: (
            connection.create_function("btrim", 1, lambda value: value.strip()),
            connection.create_function("char_length", 1, len),
        ),
    )
    StorageDeletion.__table__.create(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    storage_key = "raw/owner/dataset/version.csv"
    file_path = resolve_storage_path(settings, storage_key)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(b"dataset")
    deletion_id = uuid4()
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    with factory() as db:
        db.add(
            StorageDeletion(
                id=deletion_id,
                storage_key=storage_key,
                file_kind="raw_upload",
                source_type="dataset_version",
                source_id=uuid4(),
                status="pending",
                attempt_count=0,
                next_attempt_at=now - timedelta(seconds=1),
            )
        )
        db.commit()

    calls = 0

    def fail_once(_settings: Settings, _key: str) -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise StorageUnavailable("temporary storage failure")
        remove_storage_key(settings, _key)

    first = process_due_storage_deletions(settings, factory, now=now, remover=fail_once)
    assert first == {"completed": 0, "retried": 1}
    assert file_path.exists()
    with factory() as db:
        entry = db.get(StorageDeletion, deletion_id)
        assert entry is not None
        assert entry.status == "pending"
        assert entry.attempt_count == 1
        assert entry.last_error_code == "storage_unavailable"
        assert entry.next_attempt_at.replace(tzinfo=UTC) == now + timedelta(seconds=15)

    second = process_due_storage_deletions(
        settings,
        factory,
        now=now + timedelta(seconds=16),
        remover=fail_once,
    )
    assert second == {"completed": 1, "retried": 0}
    assert calls == 2
    assert not file_path.exists()
    with factory() as db:
        entry = db.scalar(select(StorageDeletion).where(StorageDeletion.id == deletion_id))
        assert entry is not None
        assert entry.status == "done"
        assert entry.attempt_count == 2
        assert entry.last_error_code is None
        assert entry.completed_at is not None

    third = process_due_storage_deletions(
        settings,
        factory,
        now=now + timedelta(seconds=60),
        remover=fail_once,
    )
    assert third == {"completed": 0, "retried": 0}
    assert calls == 2
    engine.dispose()

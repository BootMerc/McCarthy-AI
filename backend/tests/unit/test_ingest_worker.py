"""The ingest container reconciles orphan files before it execs the Celery worker."""

from __future__ import annotations

from pathlib import Path

import pytest

from mccarthy_api.core.settings import Settings
from mccarthy_api.tasks import ingest_worker


def test_ingest_worker_runs_startup_reconciliation_before_exec(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=tmp_path / "storage",
        storage_min_free_mb=1,
        ingest_worker_concurrency=3,
    )
    events: list[tuple[object, ...]] = []
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(
        ingest_worker,
        "run_reconciliation",
        lambda current_settings: (
            events.append(("reconcile", current_settings))
            or {"scanned": 4, "deleted": 2, "failed": 0}
        ),
    )
    monkeypatch.setattr(
        ingest_worker.os,
        "execvp",
        lambda executable, arguments: events.append(("exec", executable, arguments)),
    )

    ingest_worker.main()

    assert events[0] == ("reconcile", settings)
    assert events[1][0:2] == ("exec", "celery")
    assert events[1][2] == [
        "celery",
        "-A",
        "mccarthy_api.celery_app:celery_app",
        "worker",
        "--loglevel=INFO",
        "--queues=ingest",
        "--beat",
        "--concurrency=3",
        "--hostname=ingest@%h",
    ]


def test_ingest_worker_does_not_start_if_startup_reconciliation_fails(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=tmp_path / "storage",
        storage_min_free_mb=1,
    )
    monkeypatch.setattr(ingest_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(
        ingest_worker,
        "run_reconciliation",
        lambda _settings: (_ for _ in ()).throw(RuntimeError("database unavailable")),
    )
    monkeypatch.setattr(
        ingest_worker.os,
        "execvp",
        lambda *_arguments: (_ for _ in ()).throw(AssertionError("worker should not start")),
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        ingest_worker.main()

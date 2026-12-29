"""The orphan reconciler is bounded and only removes old, unreferenced dataset files."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets import reconcile as reconcile_module
from mccarthy_api.datasets.reconcile import reconcile_unreferenced_files
from mccarthy_api.datasets.storage import remove_storage_key, resolve_storage_path


def make_settings(storage_root: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=storage_root,
        storage_min_free_mb=1,
    )


def test_reconciler_removes_old_orphans_and_stale_staging_only(tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path / "private-storage")
    old_orphan_key = "raw/owner/dataset/orphan.csv"
    old_referenced_key = "parquet/owner/dataset/active.parquet"
    referenced_artifact_key = "artifacts/owner/job/model.skops"
    orphan_artifact_key = "artifacts/owner/job/old-model.skops"
    referenced_model_key = "models/owner/model/version/model.skops"
    orphan_model_key = "models/owner/model/old-version/model.skops"
    recent_orphan_key = "raw/owner/dataset/recent.csv"
    stale_staging_path = settings.storage_root / ".staging" / "abandoned.part"
    recent_staging_path = settings.storage_root / ".staging" / "active.part"
    for key in (
        old_orphan_key,
        old_referenced_key,
        recent_orphan_key,
        referenced_artifact_key,
        referenced_artifact_key + ".manifest.json",
        orphan_artifact_key,
        orphan_artifact_key + ".manifest.json",
        referenced_model_key,
        referenced_model_key + ".manifest.json",
        orphan_model_key,
        orphan_model_key + ".manifest.json",
    ):
        path = resolve_storage_path(settings, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test")
    stale_staging_path.parent.mkdir(parents=True, exist_ok=True)
    stale_staging_path.write_bytes(b"abandoned")
    recent_staging_path.write_bytes(b"active")

    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    old_time = (now - timedelta(days=3)).timestamp()
    recent_time = (now - timedelta(hours=1)).timestamp()
    for key in (
        old_orphan_key,
        old_referenced_key,
        referenced_artifact_key,
        referenced_artifact_key + ".manifest.json",
        orphan_artifact_key,
        orphan_artifact_key + ".manifest.json",
        referenced_model_key,
        referenced_model_key + ".manifest.json",
        orphan_model_key,
        orphan_model_key + ".manifest.json",
    ):
        path = resolve_storage_path(settings, key)
        path.touch()
        import os

        os.utime(path, (old_time, old_time))
    recent_path = resolve_storage_path(settings, recent_orphan_key)
    import os

    os.utime(recent_path, (recent_time, recent_time))
    os.utime(recent_staging_path, (recent_time, recent_time))
    os.utime(stale_staging_path, (old_time, old_time))

    monkeypatch.setattr(
        reconcile_module,
        "_referenced_keys",
        lambda _factory, _keys: {
            old_referenced_key,
            referenced_artifact_key,
            referenced_artifact_key + ".manifest.json",
            referenced_model_key,
            referenced_model_key + ".manifest.json",
        },
    )
    result = reconcile_unreferenced_files(
        settings,
        cast(sessionmaker[Session], object()),
        now=now,
        remover=remove_storage_key,
    )

    assert result == {"scanned": 11, "deleted": 6, "failed": 0}
    assert not resolve_storage_path(settings, old_orphan_key).exists()
    assert resolve_storage_path(settings, old_referenced_key).exists()
    assert resolve_storage_path(settings, recent_orphan_key).exists()
    assert not stale_staging_path.exists()
    assert recent_staging_path.exists()
    assert resolve_storage_path(settings, referenced_artifact_key).exists()
    assert resolve_storage_path(settings, referenced_artifact_key + ".manifest.json").exists()
    assert not resolve_storage_path(settings, orphan_artifact_key).exists()
    assert not resolve_storage_path(settings, orphan_artifact_key + ".manifest.json").exists()
    assert resolve_storage_path(settings, referenced_model_key).exists()
    assert resolve_storage_path(settings, referenced_model_key + ".manifest.json").exists()
    assert not resolve_storage_path(settings, orphan_model_key).exists()
    assert not resolve_storage_path(settings, orphan_model_key + ".manifest.json").exists()


def test_reconciler_caps_the_number_of_files_per_pass(tmp_path: Path, monkeypatch) -> None:
    settings = make_settings(tmp_path / "private-storage")
    for index in range(4):
        key = f"raw/owner/dataset/{index}.csv"
        path = resolve_storage_path(settings, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"orphan")
        old_time = datetime.now(UTC).timestamp() - 3 * 24 * 60 * 60
        import os

        os.utime(path, (old_time, old_time))
    monkeypatch.setattr(reconcile_module, "_referenced_keys", lambda _factory, _keys: set())

    result = reconcile_unreferenced_files(
        settings,
        cast(sessionmaker[Session], object()),
        max_files=2,
        remover=remove_storage_key,
    )

    assert result["scanned"] == 2
    assert result["deleted"] == 2
    remaining = reconcile_unreferenced_files(
        settings,
        cast(sessionmaker[Session], object()),
        max_files=2,
        remover=remove_storage_key,
    )
    assert remaining == {"scanned": 2, "deleted": 2, "failed": 0}

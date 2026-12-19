"""Private dataset storage validation and bounded-write behavior."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from starlette.datastructures import UploadFile

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import (
    EmptyUpload,
    StorageQuotaExceeded,
    StorageUnavailable,
    UploadTooLarge,
    normalize_upload_filename,
    resolve_storage_path,
    store_upload,
)


def make_settings(storage_root: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "development",
        "database_url": "postgresql+psycopg://app:password@localhost:5432/app",
        "redis_url": "redis://localhost:6379/0",
        "storage_root": storage_root,
        "storage_min_free_mb": 1,
    }
    values.update(overrides)
    return Settings(**values)


def test_filename_normalization_removes_client_paths_and_preserves_supported_suffix() -> None:
    assert normalize_upload_filename(r"C:\fakepath\sales.CSV") == ("sales.CSV", "csv")
    assert normalize_upload_filename("../../monthly.xlsx") == ("monthly.xlsx", "xlsx")


@pytest.mark.parametrize("filename", [None, "", "notes.txt", "folder/", ".."])
def test_invalid_filenames_are_rejected(filename: str | None) -> None:
    with pytest.raises(ValueError):
        normalize_upload_filename(filename)


def test_store_upload_generates_an_opaque_key_and_hashes_the_exact_bytes(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "private-storage")
    content = b"customer_id,amount\n001234,10\n"
    owner_id, dataset_id, version_id = uuid4(), uuid4(), uuid4()
    upload = UploadFile(
        file=BytesIO(content), filename="sales.csv", headers={"content-type": "text/csv"}
    )

    stored = store_upload(
        upload,
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        version_id=version_id,
        quota_remaining_bytes=1024,
    )

    assert stored.storage_key == f"raw/{owner_id}/{dataset_id}/{version_id}.csv"
    assert stored.original_filename == "sales.csv"
    assert stored.source_format == "csv"
    assert stored.size_bytes == len(content)
    assert stored.sha256 == hashlib.sha256(content).hexdigest()
    assert resolve_storage_path(settings, stored.storage_key).read_bytes() == content
    assert stored.storage_key not in str(resolve_storage_path(settings, stored.storage_key).parent)


def test_store_upload_removes_staging_file_after_empty_or_oversized_input(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "private-storage", max_upload_mb=1)
    common = {
        "settings": settings,
        "owner_id": uuid4(),
        "dataset_id": uuid4(),
        "version_id": uuid4(),
        "quota_remaining_bytes": 2 * 1024 * 1024,
    }

    with pytest.raises(EmptyUpload):
        store_upload(UploadFile(file=BytesIO(b""), filename="empty.csv"), **common)
    with pytest.raises(UploadTooLarge):
        store_upload(
            UploadFile(file=BytesIO(b"x" * (1024 * 1024 + 1)), filename="large.csv"), **common
        )

    staging = settings.storage_root / ".staging"
    assert list(staging.iterdir()) == []


def test_store_upload_enforces_remaining_user_quota_during_the_copy(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "private-storage")
    upload = UploadFile(file=BytesIO(b"0123456789"), filename="quota.csv")

    with pytest.raises(StorageQuotaExceeded):
        store_upload(
            upload,
            settings,
            owner_id=uuid4(),
            dataset_id=uuid4(),
            version_id=uuid4(),
            quota_remaining_bytes=9,
        )

    assert list((settings.storage_root / ".staging").iterdir()) == []


def test_storage_key_traversal_is_rejected(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "private-storage")
    with pytest.raises(StorageUnavailable):
        resolve_storage_path(settings, "raw/../../outside.csv")

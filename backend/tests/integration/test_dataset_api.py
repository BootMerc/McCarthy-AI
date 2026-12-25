"""Real PostgreSQL and Redis coverage for authenticated dataset upload and library APIs."""

from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta
from ipaddress import IPv6Address
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.rate_limits import pseudonymize_email
from mccarthy_api.app import create_app
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import (
    Dataset,
    DatasetVersion,
    IngestionJob,
    StorageDeletion,
    TrainingJob,
)
from mccarthy_api.datasets.reconcile import reconcile_unreferenced_files
from mccarthy_api.datasets.storage import resolve_storage_path
from mccarthy_api.tasks.storage import process_due_storage_deletions

pytestmark = pytest.mark.integration
PASSWORD = "a correct horse battery staple 2026"


def _new_ip() -> str:
    return str(IPv6Address(uuid4().int))


def _settings(storage_root: Path, **overrides: object):
    return get_settings().model_copy(
        update={
            "app_env": "development",
            "session_cookie_secure": False,
            "storage_root": storage_root,
            "storage_min_free_mb": 1,
            **overrides,
        }
    )


def _sign_in(client: TestClient, email: str, display_name: str) -> None:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    registered = client.post(
        "/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "display_name": display_name, "password": PASSWORD},
    )
    assert registered.status_code == 200

    csrf = client.get("/auth/csrf").json()["csrf_token"]
    logged_in = client.post(
        "/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "password": PASSWORD},
    )
    assert logged_in.status_code == 200, logged_in.text


def _cleanup(settings, emails: list[str], ips: list[str]) -> None:
    engine = create_database_engine(settings)
    redis_client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    try:
        with Session(engine) as db:
            users = list(db.scalars(select(User).where(User.email.in_(emails))))
            user_ids = [user.id for user in users]
            version_ids = (
                list(
                    db.scalars(
                        select(DatasetVersion.id)
                        .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
                        .where(Dataset.owner_id.in_(user_ids))
                    )
                )
                if user_ids
                else []
            )
            if version_ids:
                db.execute(
                    delete(StorageDeletion).where(
                        StorageDeletion.source_type == "dataset_version",
                        StorageDeletion.source_id.in_(version_ids),
                    )
                )
            for user in users:
                db.delete(user)
            db.commit()
        email_keys = [
            pseudonymize_email(email, settings.auth_rate_limit_pepper) for email in emails
        ]
        redis_keys = [
            *[f"auth:register:email:{key}" for key in email_keys],
            *[f"auth:login:email:{key}" for key in email_keys],
            *[f"auth:register:ip:{ip}" for ip in ips],
            *[f"auth:login:ip:{ip}" for ip in ips],
            *[f"auth:login:ip-cooldown:{ip}" for ip in ips],
        ]
        redis_client.delete(*redis_keys)
    finally:
        redis_client.close()
        engine.dispose()


def _upload(client: TestClient, name: str, filename: str, content: bytes):
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(
        "/datasets",
        headers={"X-CSRF-Token": csrf},
        data={"name": name},
        files={"file": (filename, content, "text/csv")},
    )


def _seed_deletion_dataset(
    settings,
    email: str,
    *,
    running: bool = False,
) -> tuple[UUID, list[Path]]:
    """Create a ready or actively processing dataset and corresponding private storage files."""
    engine = create_database_engine(settings)
    now = datetime.now(UTC)
    try:
        with Session(engine) as db:
            owner = db.scalar(select(User).where(User.email == email))
            assert owner is not None
            dataset = Dataset(owner_id=owner.id, name="Delete me")
            db.add(dataset)
            db.flush()
            version_id = uuid4()
            raw_key = f"raw/{owner.id}/{dataset.id}/{version_id}.csv"
            parquet_key = (
                None
                if running
                else f"parquet/{owner.id}/{dataset.id}/{version_id}/snapshot.parquet"
            )
            version = DatasetVersion(
                id=version_id,
                dataset_id=dataset.id,
                version_number=1,
                original_filename="source.csv",
                source_format="csv",
                raw_storage_key=raw_key,
                raw_size_bytes=12,
                raw_sha256=hashlib.sha256(b"source-data").hexdigest(),
                parquet_storage_key=parquet_key,
                parquet_size_bytes=None if running else 512,
                status="processing" if running else "ready",
                row_count=None if running else 2,
                column_count=None if running else 2,
                profile=None if running else {"columns": []},
                processing_started_at=now if running else None,
                completed_at=None if running else now,
            )
            db.add(version)
            db.flush()
            job = IngestionJob(
                dataset_version_id=version.id,
                status="running" if running else "succeeded",
                attempt_count=1,
                started_at=now,
                heartbeat_at=now,
                completed_at=now if not running else None,
            )
            db.add(job)
            dataset_id = dataset.id
            db.commit()

        keys = [raw_key]
        if parquet_key is not None:
            keys.append(parquet_key)
        paths = [resolve_storage_path(settings, key) for key in keys]
        for index, path in enumerate(paths):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"source-data" if index == 0 else b"parquet-snapshot")
        return dataset_id, paths
    finally:
        engine.dispose()


def test_dataset_upload_library_versions_and_rename_use_private_storage(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "owner-storage")
    email = f"dataset-{uuid4().hex}@example.test"
    ip = _new_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8100)) as client:
            _sign_in(client, email, "Dataset Owner")

            content = b"customer_id,amount\n001234,10\n002345,20\n"
            created = _upload(client, "Sales", "sales.csv", content)
            assert created.status_code == 201, created.text
            created_body = created.json()
            dataset_id = created_body["dataset"]["id"]
            version_id = created_body["version"]["id"]
            assert created_body["version"]["version_number"] == 1
            assert created_body["version"]["status"] == "queued"
            assert "raw_storage_key" not in created.text
            assert "storage_key" not in created.text

            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    version = db.get(DatasetVersion, version_id)
                    job = db.scalar(
                        select(IngestionJob).where(IngestionJob.dataset_version_id == version_id)
                    )
                    assert version is not None and job is not None
                    assert job.status == "queued"
                    assert job.attempt_count == 0
                    stored_path = resolve_storage_path(settings, version.raw_storage_key)
                    assert stored_path.read_bytes() == content
            finally:
                engine.dispose()

            listing = client.get("/datasets")
            assert listing.status_code == 200
            assert listing.json()["total"] == 1
            assert listing.json()["items"][0]["version_count"] == 1

            detail = client.get(f"/datasets/{dataset_id}")
            assert detail.status_code == 200
            assert detail.json()["versions"][0]["original_filename"] == "sales.csv"
            assert detail.json()["versions"][0]["raw_size_bytes"] == len(content)

            csrf = client.get("/auth/csrf").json()["csrf_token"]
            renamed = client.patch(
                f"/datasets/{dataset_id}",
                headers={"X-CSRF-Token": csrf},
                json={"name": "Quarterly Sales"},
            )
            assert renamed.status_code == 200
            assert renamed.json()["name"] == "Quarterly Sales"

            csrf = client.get("/auth/csrf").json()["csrf_token"]
            second_version = client.post(
                f"/datasets/{dataset_id}/versions",
                headers={"X-CSRF-Token": csrf},
                files={"file": ("sales-q2.xlsx", b"excel-file-bytes", "application/octet-stream")},
            )
            assert second_version.status_code == 201, second_version.text
            assert second_version.json()["version"]["version_number"] == 2
            assert second_version.json()["version"]["source_format"] == "xlsx"

            limits = client.get("/system/limits")
            assert limits.status_code == 200
            assert limits.json()["storage_used_bytes"] == len(content) + len(b"excel-file-bytes")
            assert limits.json()["storage_remaining_bytes"] == (
                limits.json()["storage_quota_bytes"] - limits.json()["storage_used_bytes"]
            )
    finally:
        _cleanup(settings, [email], [ip])


def test_dataset_routes_never_disclose_another_users_datasets(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "shared-test-storage")
    first_email = f"first-{uuid4().hex}@example.test"
    second_email = f"second-{uuid4().hex}@example.test"
    first_ip, second_ip = _new_ip(), _new_ip()
    try:
        with (
            TestClient(create_app(settings=settings), client=(first_ip, 8101)) as owner,
            TestClient(create_app(settings=settings), client=(second_ip, 8102)) as other,
        ):
            _sign_in(owner, first_email, "First Dataset Owner")
            _sign_in(other, second_email, "Second Dataset Owner")
            created = _upload(owner, "Private", "private.csv", b"secret,value\nowned,1\n")
            assert created.status_code == 201, created.text
            dataset_id = created.json()["dataset"]["id"]
            version_id = created.json()["version"]["id"]

            assert other.get("/datasets").json()["total"] == 0
            assert other.get(f"/datasets/{dataset_id}").status_code == 404
            assert other.get(f"/datasets/{dataset_id}/deletion-impact").status_code == 404
            assert (
                other.get(f"/datasets/{dataset_id}/versions/{version_id}/preview").status_code
                == 404
            )

            impact = owner.get(f"/datasets/{dataset_id}/deletion-impact")
            assert impact.status_code == 200, impact.text

            csrf = other.get("/auth/csrf").json()["csrf_token"]
            foreign_delete = other.delete(
                f"/datasets/{dataset_id}",
                params={"cascade": "true", "impact_token": impact.json()["impact_token"]},
                headers={"X-CSRF-Token": csrf},
            )
            assert foreign_delete.status_code == 404
            attempt = other.post(
                f"/datasets/{dataset_id}/versions",
                headers={"X-CSRF-Token": csrf},
                files={"file": ("stolen.csv", b"x,y\n1,2\n", "text/csv")},
            )
            assert attempt.status_code == 404
    finally:
        _cleanup(settings, [first_email, second_email], [first_ip, second_ip])


def test_dataset_deletion_requires_fresh_impact_and_purges_journaled_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stale preview changes nothing; a fresh confirmation journals and removes both files."""
    from mccarthy_api.datasets import router as datasets_router

    settings = _settings(tmp_path / "deletion-storage")
    email, ip = f"delete-{uuid4().hex}@example.test", _new_ip()
    monkeypatch.setattr(datasets_router, "_queue_storage_purge", lambda: None)
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8103)) as client:
            _sign_in(client, email, "Dataset Deletion Owner")
            dataset_id, file_paths = _seed_deletion_dataset(settings, email)

            preview = client.get(f"/datasets/{dataset_id}/deletion-impact")
            assert preview.status_code == 200, preview.text
            original_impact = preview.json()
            assert original_impact["total_file_count"] == 2
            assert original_impact["total_bytes"] == 524
            assert original_impact["blockers"] == []

            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    dataset = db.get(Dataset, dataset_id)
                    assert dataset is not None
                    dataset.name = "Renamed after preview"
                    db.commit()

                csrf = client.get("/auth/csrf").json()["csrf_token"]
                stale = client.delete(
                    f"/datasets/{dataset_id}",
                    params={
                        "cascade": "true",
                        "impact_token": original_impact["impact_token"],
                    },
                    headers={"X-CSRF-Token": csrf},
                )
                assert stale.status_code == 409, stale.text
                assert stale.json()["error"]["code"] == "deletion_impact_stale"
                fresh_impact = stale.json()["impact"]
                assert fresh_impact["dataset"]["name"] == "Renamed after preview"
                assert all(path.exists() for path in file_paths)

                csrf = client.get("/auth/csrf").json()["csrf_token"]
                deleted = client.delete(
                    f"/datasets/{dataset_id}",
                    params={
                        "cascade": "true",
                        "impact_token": fresh_impact["impact_token"],
                    },
                    headers={"X-CSRF-Token": csrf},
                )
                assert deleted.status_code == 202, deleted.text
                assert deleted.json()["files_queued"] == 2
                assert deleted.json()["total_bytes"] == 524
                assert all(path.exists() for path in file_paths)

                factory = create_session_factory(engine)
                purged = process_due_storage_deletions(settings, factory)
                assert purged == {"completed": 2, "retried": 0}
                assert all(not path.exists() for path in file_paths)
                with Session(engine) as db:
                    assert db.get(Dataset, dataset_id) is None
                    expected_keys = {
                        path.relative_to(settings.storage_root).as_posix() for path in file_paths
                    }
                    journal = list(
                        db.scalars(
                            select(StorageDeletion).where(
                                StorageDeletion.storage_key.in_(expected_keys)
                            )
                        )
                    )
                    assert {entry.storage_key for entry in journal} == expected_keys
                    assert len(journal) == 2
                    assert {entry.status for entry in journal} == {"done"}
                    assert {entry.file_kind for entry in journal} == {
                        "raw_upload",
                        "parquet_snapshot",
                    }
            finally:
                engine.dispose()
    finally:
        _cleanup(settings, [email], [ip])


def test_dataset_deletion_is_blocked_while_an_ingestion_job_is_running(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A currently running job blocks deletion and creates no journal entries."""
    from mccarthy_api.datasets import router as datasets_router

    settings = _settings(tmp_path / "blocked-deletion-storage")
    email, ip = f"blocked-delete-{uuid4().hex}@example.test", _new_ip()
    monkeypatch.setattr(datasets_router, "_queue_storage_purge", lambda: None)
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8104)) as client:
            _sign_in(client, email, "Active Dataset Owner")
            dataset_id, file_paths = _seed_deletion_dataset(settings, email, running=True)

            preview = client.get(f"/datasets/{dataset_id}/deletion-impact")
            assert preview.status_code == 200, preview.text
            assert preview.json()["blockers"] == [
                {
                    "code": "running_ingestion_jobs",
                    "count": 1,
                    "message": "Wait for active dataset processing to finish before deleting.",
                }
            ]

            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    journal_before = set(db.scalars(select(StorageDeletion.id)))

                csrf = client.get("/auth/csrf").json()["csrf_token"]
                blocked = client.delete(
                    f"/datasets/{dataset_id}",
                    params={"cascade": "true", "impact_token": preview.json()["impact_token"]},
                    headers={"X-CSRF-Token": csrf},
                )
                assert blocked.status_code == 409, blocked.text
                assert blocked.json()["error"]["code"] == "dataset_delete_blocked"
                assert all(path.exists() for path in file_paths)

                with Session(engine) as db:
                    assert db.get(Dataset, dataset_id) is not None
                    assert set(db.scalars(select(StorageDeletion.id))) == journal_before
            finally:
                engine.dispose()
    finally:
        _cleanup(settings, [email], [ip])


def test_dataset_deletion_is_blocked_while_a_training_job_is_queued(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A queued training request retains the immutable source snapshot until it is handled."""
    from mccarthy_api.datasets import router as datasets_router

    settings = _settings(tmp_path / "queued-training-deletion-storage")
    email, ip = f"queued-training-delete-{uuid4().hex}@example.test", _new_ip()
    monkeypatch.setattr(datasets_router, "_queue_storage_purge", lambda: None)
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8106)) as client:
            _sign_in(client, email, "Queued Training Owner")
            dataset_id, file_paths = _seed_deletion_dataset(settings, email)

            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    dataset = db.get(Dataset, dataset_id)
                    assert dataset is not None
                    owner_id = dataset.owner_id
                    version = db.scalar(
                        select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id)
                    )
                    assert version is not None
                    db.add(
                        TrainingJob(
                            owner_id=owner_id,
                            dataset_version_id=version.id,
                            status="queued",
                            task_type="classification",
                            algorithm_id="logistic_regression",
                            algorithm_parameters={"C": 1.0},
                            experiment_config={"target_column": "target"},
                            matrix_format="dense",
                            memory_estimate_bytes=1024,
                            memory_budget_bytes=4096,
                            train_rows=2,
                            generated_feature_count=1,
                        )
                    )
                    db.commit()

                preview = client.get(f"/datasets/{dataset_id}/deletion-impact")
                assert preview.status_code == 200, preview.text
                impact = preview.json()
                assert impact["training_jobs"]["queued"] == 1
                assert impact["blockers"] == [
                    {
                        "code": "queued_training_jobs",
                        "count": 1,
                        "message": "Wait for queued model training jobs to finish or be cancelled before deleting.",
                    }
                ]
                with Session(engine) as db:
                    journal_before = set(db.scalars(select(StorageDeletion.id)))

                csrf = client.get("/auth/csrf").json()["csrf_token"]
                blocked = client.delete(
                    f"/datasets/{dataset_id}",
                    params={"cascade": "true", "impact_token": impact["impact_token"]},
                    headers={"X-CSRF-Token": csrf},
                )
                assert blocked.status_code == 409, blocked.text
                assert blocked.json()["error"]["code"] == "dataset_delete_blocked"
                assert all(path.exists() for path in file_paths)
                with Session(engine) as db:
                    assert db.get(Dataset, dataset_id) is not None
                    assert set(db.scalars(select(StorageDeletion.id))) == journal_before
                    assert (
                        db.scalar(select(TrainingJob.id).where(TrainingJob.owner_id == owner_id))
                        is not None
                    )
            finally:
                engine.dispose()
    finally:
        _cleanup(settings, [email], [ip])


def test_storage_reconciliation_removes_only_old_unreferenced_dataset_files(
    tmp_path: Path,
) -> None:
    """Old orphan files are removed while referenced files and staging data are retained."""
    settings = _settings(tmp_path / "reconcile-storage")
    email, ip = f"reconcile-{uuid4().hex}@example.test", _new_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8105)) as client:
            _sign_in(client, email, "Storage Reconciliation Owner")
            _, referenced_paths = _seed_deletion_dataset(settings, email)

            orphan_key = "raw/orphan-owner/orphan-dataset/old-upload.csv"
            orphan_path = resolve_storage_path(settings, orphan_key)
            orphan_path.parent.mkdir(parents=True, exist_ok=True)
            orphan_path.write_bytes(b"orphan")
            staging_path = settings.storage_root / ".staging" / "old-upload.part"
            staging_path.parent.mkdir(parents=True, exist_ok=True)
            staging_path.write_bytes(b"incomplete")
            active_staging_path = settings.storage_root / ".staging" / "active-upload.part"
            active_staging_path.write_bytes(b"active")

            old_timestamp = (datetime.now(UTC) - timedelta(days=3)).timestamp()
            recent_timestamp = (datetime.now(UTC) - timedelta(hours=1)).timestamp()
            for path in [*referenced_paths, orphan_path, staging_path]:
                os.utime(path, (old_timestamp, old_timestamp))
            os.utime(active_staging_path, (recent_timestamp, recent_timestamp))

            engine = create_database_engine(settings)
            try:
                factory = create_session_factory(engine)
                result = reconcile_unreferenced_files(settings, factory)
            finally:
                engine.dispose()

            assert result == {"scanned": 4, "deleted": 2, "failed": 0}
            assert not orphan_path.exists()
            assert all(path.exists() for path in referenced_paths)
            assert not staging_path.exists()
            assert active_staging_path.exists()
    finally:
        _cleanup(settings, [email], [ip])


def test_upload_enforces_file_limit_and_per_user_storage_quota(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path / "quota-storage",
        max_upload_mb=1,
        user_storage_quota_mb=1,
        max_queued_ingest_jobs=5,
    )
    email = f"quota-{uuid4().hex}@example.test"
    ip = _new_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8103)) as client:
            _sign_in(client, email, "Quota Dataset Owner")
            first = _upload(client, "First", "first.csv", b"a" * (700 * 1024))
            assert first.status_code == 201, first.text

            quota_exceeded = _upload(client, "Second", "second.csv", b"b" * (400 * 1024))
            assert quota_exceeded.status_code == 413
            assert quota_exceeded.json()["error"]["code"] == "storage_quota_exceeded"

            file_too_large = _upload(
                client,
                "Too Large",
                "large.csv",
                b"c" * (1024 * 1024 + 32 * 1024),
            )
            assert file_too_large.status_code == 413
            assert file_too_large.json()["error"]["code"] == "file_too_large"

            body_too_large = _upload(
                client,
                "Oversized Request",
                "request.csv",
                b"d" * (2 * 1024 * 1024),
            )
            assert body_too_large.status_code == 413
            assert body_too_large.json()["error"]["code"] == "upload_request_too_large"

            csrf = client.get("/auth/csrf").json()["csrf_token"]
            multiple_files = client.post(
                "/datasets",
                headers={"X-CSRF-Token": csrf},
                data={"name": "Multiple Files"},
                files=[
                    ("file", ("one.csv", b"a,b\n1,2\n", "text/csv")),
                    ("other", ("two.csv", b"c,d\n3,4\n", "text/csv")),
                ],
            )
            assert multiple_files.status_code == 400
    finally:
        _cleanup(settings, [email], [ip])


def test_global_ingestion_queue_limit_is_enforced_atomically(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "queue-storage", max_queued_ingest_jobs=1)
    email = f"queue-{uuid4().hex}@example.test"
    ip = _new_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8104)) as client:
            _sign_in(client, email, "Queue Dataset Owner")
            first = _upload(client, "Queued", "queued.csv", b"a,b\n1,2\n")
            assert first.status_code == 201, first.text

            second = _upload(client, "Blocked", "blocked.csv", b"a,b\n3,4\n")
            assert second.status_code == 429
            assert second.json()["error"]["code"] == "queue_full"
    finally:
        _cleanup(settings, [email], [ip])

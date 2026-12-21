"""Real PostgreSQL and Redis coverage for authenticated dataset upload and library APIs."""

from __future__ import annotations

from ipaddress import IPv6Address
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.rate_limits import pseudonymize_email
from mccarthy_api.app import create_app
from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import DatasetVersion, IngestionJob
from mccarthy_api.datasets.storage import resolve_storage_path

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
            assert (
                other.get(f"/datasets/{dataset_id}/versions/{version_id}/preview").status_code
                == 404
            )

            csrf = other.get("/auth/csrf").json()["csrf_token"]
            attempt = other.post(
                f"/datasets/{dataset_id}/versions",
                headers={"X-CSRF-Token": csrf},
                files={"file": ("stolen.csv", b"x,y\n1,2\n", "text/csv")},
            )
            assert attempt.status_code == 404
    finally:
        _cleanup(settings, [first_email, second_email], [first_ip, second_ip])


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

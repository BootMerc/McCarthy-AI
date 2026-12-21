"""Real worker integration tests for durable dataset ingestion and recovery."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select, update

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.passwords import hash_password
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import DatasetVersion, IngestionJob, StorageDeletion

pytestmark = pytest.mark.integration


def _upload(client: httpx.Client, name: str, filename: str, content: bytes) -> UUID:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/datasets",
        headers={"X-CSRF-Token": csrf},
        data={"name": name},
        files={"file": (filename, content, "text/csv")},
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["version"]["id"])


def _wait_for_terminal_jobs(
    factory, job_ids: list[UUID], timeout_seconds: int = 90
) -> dict[UUID, IngestionJob]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            jobs = {
                job.id: job
                for job in db.scalars(select(IngestionJob).where(IngestionJob.id.in_(job_ids)))
            }
            if len(jobs) == len(job_ids) and all(
                job.status in {"succeeded", "failed"} for job in jobs.values()
            ):
                return jobs
        time.sleep(0.25)
    raise AssertionError("Dataset ingestion worker did not finish within the integration timeout.")


def _wait_for_storage_deletions(
    factory,
    version_ids: list[UUID],
    expected_count: int,
    timeout_seconds: int = 45,
):
    """Wait until the live ingest worker has completed every deletion journal entry."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            entries = list(
                db.scalars(
                    select(StorageDeletion).where(
                        StorageDeletion.source_type == "dataset_version",
                        StorageDeletion.source_id.in_(version_ids),
                    )
                )
            )
            if len(entries) == expected_count and all(entry.status == "done" for entry in entries):
                return entries
        time.sleep(0.25)
    raise AssertionError("The ingest worker did not finish the dataset storage purge.")


def test_worker_parses_csv_rejects_malformed_input_and_recovers_stale_jobs() -> None:
    """Exercise real Redis delivery, atomic duplicate claims, parsing and stale recovery."""
    from mccarthy_api.celery_app import celery_app
    from mccarthy_api.tasks.ingest import dispatch_queued_ingestions

    settings = get_settings()
    api_url = os.environ.get("API_PROXY_TARGET")
    assert api_url, "The isolated stack test must set API_PROXY_TARGET to the running API."
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    owner_id = uuid4()
    job_ids: list[UUID] = []
    version_ids: dict[str, UUID] = {}
    password = "a correct horse battery staple 2026"
    try:
        with factory() as db:
            user = User(
                id=owner_id,
                email=f"ingestion-{owner_id.hex}@example.test",
                display_name="Ingestion Test Owner",
                password_hash=hash_password(password),
            )
            db.add(user)
            db.commit()

        with httpx.Client(base_url=api_url, timeout=30) as client:
            csrf = client.get("/auth/csrf").json()["csrf_token"]
            login = client.post(
                "/auth/login",
                headers={"X-CSRF-Token": csrf},
                json={"email": f"ingestion-{owner_id.hex}@example.test", "password": password},
            )
            assert login.status_code == 200, login.text

            valid_version = _upload(
                client,
                "Valid CSV",
                "customers.csv",
                b"customer_id,amount\n001234,10\n000777,20\n",
            )
            bad_version = _upload(
                client,
                "Malformed CSV",
                "malformed.csv",
                b'a,b\n"unterminated,2\n',
            )
            stale_version = _upload(
                client,
                "Recovered CSV",
                "recovered.csv",
                b"record_id,value\n000045,7\n",
            )
            version_ids = {
                "valid": valid_version,
                "malformed": bad_version,
                "stale": stale_version,
            }

            with factory() as db:
                jobs = {
                    job.dataset_version_id: job
                    for job in db.scalars(
                        select(IngestionJob).where(
                            IngestionJob.dataset_version_id.in_(version_ids.values())
                        )
                    )
                }
                valid_job = next(
                    job.id for job in jobs.values() if job.dataset_version_id == valid_version
                )
                bad_job = next(
                    job.id for job in jobs.values() if job.dataset_version_id == bad_version
                )
                stale_job = next(
                    job.id for job in jobs.values() if job.dataset_version_id == stale_version
                )
                stale_time = datetime.now(UTC) - timedelta(minutes=10)
                db.execute(
                    update(IngestionJob)
                    .where(IngestionJob.id == stale_job)
                    .values(
                        status="running",
                        attempt_count=1,
                        celery_task_id="lost-worker-task",
                        started_at=stale_time,
                        heartbeat_at=stale_time,
                    )
                )
                db.execute(
                    update(DatasetVersion)
                    .where(DatasetVersion.id == stale_version)
                    .values(status="processing", processing_started_at=stale_time)
                )
                db.commit()

            job_ids = [valid_job, bad_job, stale_job]
            dispatch_queued_ingestions()
            # A duplicate message must not claim a job already running or completed.
            celery_app.send_task(
                "mccarthy_api.tasks.ingest.process_dataset_version",
                args=[str(valid_job)],
                queue="ingest",
            )
            jobs = _wait_for_terminal_jobs(factory, job_ids)

            assert jobs[valid_job].status == "succeeded"
            assert jobs[valid_job].attempt_count == 1
            assert jobs[bad_job].status == "failed"
            assert jobs[bad_job].error_code == "malformed_csv"
            assert jobs[stale_job].status == "succeeded"
            assert jobs[stale_job].attempt_count == 2

            with factory() as db:
                valid = db.get(DatasetVersion, valid_version)
                malformed = db.get(DatasetVersion, bad_version)
                recovered = db.get(DatasetVersion, stale_version)
                assert valid is not None and valid.status == "ready"
                assert valid.parquet_storage_key is not None
                assert valid.parquet_size_bytes is not None and valid.parquet_size_bytes > 0
                assert valid.row_count == 2 and valid.column_count == 2
                assert valid.profile is not None
                assert malformed is not None and malformed.status == "failed"
                assert malformed.error_code == "malformed_csv"
                assert malformed.parquet_storage_key is None
                assert recovered is not None and recovered.status == "ready"
                valid_dataset_id = valid.dataset_id

            detail = client.get(f"/datasets/{valid_dataset_id}")
            assert detail.status_code == 200, detail.text
            profile = detail.json()["versions"][0]["profile"]
            assert [column["name"] for column in profile["columns"]] == [
                "customer_id",
                "amount",
            ]
            assert profile["columns"][0]["examples"] == ["001234", "000777"]

            preview = client.get(
                f"/datasets/{valid_dataset_id}/versions/{valid_version}/preview?limit=1"
            )
            assert preview.status_code == 200, preview.text
            assert preview.json() == {
                "version_id": str(valid_version),
                "columns": ["customer_id", "amount"],
                "rows": [{"customer_id": "001234", "amount": 10}],
                "total_rows": 2,
                "returned_rows": 1,
                "truncated": True,
                "columns_truncated": False,
            }

            # Delete all three real datasets through the API. The API publishes purge tasks;
            # this poll proves the running ingest worker consumed them and completed the journal.
            with factory() as db:
                versions = list(
                    db.scalars(
                        select(DatasetVersion).where(DatasetVersion.id.in_(version_ids.values()))
                    )
                )
                dataset_ids = list(dict.fromkeys(version.dataset_id for version in versions))
                expected_deletions = sum(
                    1 + (version.parquet_storage_key is not None) for version in versions
                )

            for dataset_id in dataset_ids:
                impact = client.get(f"/datasets/{dataset_id}/deletion-impact")
                assert impact.status_code == 200, impact.text
                assert impact.json()["blockers"] == []
                csrf = client.get("/auth/csrf").json()["csrf_token"]
                deleted = client.delete(
                    f"/datasets/{dataset_id}",
                    params={
                        "cascade": "true",
                        "impact_token": impact.json()["impact_token"],
                    },
                    headers={"X-CSRF-Token": csrf},
                )
                assert deleted.status_code == 202, deleted.text

            deletion_entries = _wait_for_storage_deletions(
                factory,
                list(version_ids.values()),
                expected_deletions,
            )
            assert len(deletion_entries) == expected_deletions == 5
            assert all(entry.status == "done" for entry in deletion_entries)
            assert sum(entry.file_kind == "raw_upload" for entry in deletion_entries) == 3
            assert sum(entry.file_kind == "parquet_snapshot" for entry in deletion_entries) == 2
            for dataset_id in dataset_ids:
                assert client.get(f"/datasets/{dataset_id}").status_code == 404
    finally:
        with factory() as db:
            user = db.get(User, owner_id)
            if user is not None:
                db.delete(user)
                db.commit()
        engine.dispose()

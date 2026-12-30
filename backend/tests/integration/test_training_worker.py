"""Real PostgreSQL, Redis, Parquet and worker coverage for durable model training."""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete, select, update

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.passwords import hash_password
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import (
    DatasetVersion,
    IngestionJob,
    StorageDeletion,
    TrainingJob,
    TrainingJobLog,
)

pytestmark = pytest.mark.integration


def _login(client: httpx.Client, email: str, password: str) -> None:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text


def _upload_dataset(
    client: httpx.Client, name: str, filename: str, content: bytes
) -> tuple[UUID, UUID]:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/datasets",
        headers={"X-CSRF-Token": csrf},
        data={"name": name},
        files={"file": (filename, content, "text/csv")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return UUID(body["dataset"]["id"]), UUID(body["version"]["id"])


def _wait_for_ingestion(factory, version_id: UUID, timeout_seconds: int = 90) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            job = db.scalar(
                select(IngestionJob).where(IngestionJob.dataset_version_id == version_id)
            )
            version = db.get(DatasetVersion, version_id)
            if job is not None and job.status in {"succeeded", "failed"}:
                assert job.status == "succeeded", job.error_code
                assert version is not None and version.status == "ready"
                return
        time.sleep(0.25)
    raise AssertionError(
        "Dataset ingestion did not finish before the training worker test timeout."
    )


def _wait_for_training_job(factory, job_id: UUID, timeout_seconds: int = 120) -> TrainingJob:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            job = db.get(TrainingJob, job_id)
            if job is not None and job.status in {"succeeded", "failed", "cancelled"}:
                return job
        time.sleep(0.25)
    with factory() as db:
        job = db.get(TrainingJob, job_id)
        status = "missing" if job is None else f"{job.status}/{job.stage}/{job.error_code}"
    raise AssertionError(f"Training worker did not finish within the timeout: {status}.")


def _wait_for_training_storage_deletions(
    factory, version_id: UUID, job_ids: list[UUID], expected_count: int, timeout_seconds: int = 45
) -> list[StorageDeletion]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            entries = list(
                db.scalars(
                    select(StorageDeletion).where(
                        StorageDeletion.source_id.in_([version_id, *job_ids])
                    )
                )
            )
            if len(entries) == expected_count and all(entry.status == "done" for entry in entries):
                return entries
        time.sleep(0.25)
    raise AssertionError("The ingestion worker did not purge the model artifact and manifest.")


def test_training_worker_recovers_stale_lease_saves_artifact_and_exposes_logs() -> None:
    """Recover an expired lease, fit on the isolated queue, and purge the saved artifact safely."""
    from mccarthy_api.celery_app import celery_app
    from mccarthy_api.tasks.training import dispatch_queued_training_jobs

    settings = get_settings()
    api_url = os.environ.get("API_PROXY_TARGET")
    assert api_url, "The isolated stack test must set API_PROXY_TARGET to the running API."
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    owner_id = uuid4()
    other_owner_id = uuid4()
    dataset_id: UUID | None = None
    version_id: UUID | None = None
    job_id: UUID | None = None
    comparison_job_id: UUID | None = None
    email = f"training-worker-{owner_id.hex}@example.test"
    other_email = f"training-worker-other-{other_owner_id.hex}@example.test"
    password = "a correct horse battery staple 2026"
    client: httpx.Client | None = None
    other_client: httpx.Client | None = None

    try:
        client = httpx.Client(base_url=api_url, timeout=30)
        with factory() as db:
            db.add(
                User(
                    id=owner_id,
                    email=email,
                    display_name="Training Worker Test Owner",
                    password_hash=hash_password(password),
                )
            )
            db.add(
                User(
                    id=other_owner_id,
                    email=other_email,
                    display_name="Training Worker Isolation Test Owner",
                    password_hash=hash_password(password),
                )
            )
            db.commit()

        _login(client, email, password)
        catalog_response = client.get("/training-jobs/algorithms")
        assert catalog_response.status_code == 200, catalog_response.text
        assert catalog_response.headers["cache-control"] == "private, no-store"
        catalog = catalog_response.json()["items"]
        assert len(catalog) == 14
        assert sum(item["task_type"] == "classification" for item in catalog) == 7
        assert sum(item["task_type"] == "regression" for item in catalog) == 7
        logistic = next(item for item in catalog if item["id"] == "logistic_regression")
        assert logistic["available"] is True
        assert {item["name"] for item in logistic["parameters"]} >= {"C", "solver"}

        empty_jobs = client.get("/training-jobs")
        assert empty_jobs.status_code == 200, empty_jobs.text
        assert empty_jobs.headers["cache-control"] == "private, no-store"
        assert empty_jobs.json() == {
            "items": [],
            "total": 0,
            "limit": 25,
            "offset": 0,
        }

        other_client = httpx.Client(base_url=api_url, timeout=30)
        _login(other_client, other_email, password)
        other_empty_jobs = other_client.get("/training-jobs")
        assert other_empty_jobs.status_code == 200, other_empty_jobs.text
        assert other_empty_jobs.json()["items"] == []

        csv_lines = ["amount,region,target"]
        csv_lines.extend(
            f"{float(index)},{'north' if index % 2 else 'south'},{'yes' if index % 2 else 'no'}"
            for index in range(60)
        )
        dataset_id, version_id = _upload_dataset(
            client,
            "Training worker integration cohort",
            "training.csv",
            ("\n".join(csv_lines) + "\n").encode(),
        )
        _wait_for_ingestion(factory, version_id)

        submission_payload: dict[str, object] = {
            "task_type": "classification",
            "target_column": "target",
            "features": [
                {"column": "amount", "missing_strategy": "mean"},
                {
                    "column": "region",
                    "missing_strategy": "most_frequent",
                    "encoding": "one_hot",
                },
            ],
            "remove_duplicates": False,
            "train_percent": 70,
            "validation_percent": 0,
            "test_percent": 30,
            "random_seed": 42,
            "stratify": True,
            "matrix_format": "auto",
            "algorithm_id": "logistic_regression",
            "algorithm_parameters": {"C": 1.0},
        }
        csrf = client.get("/auth/csrf").json()["csrf_token"]
        submitted = client.post(
            f"/datasets/{dataset_id}/versions/{version_id}/training-jobs",
            headers={"X-CSRF-Token": csrf},
            json=submission_payload,
        )
        assert submitted.status_code == 202, submitted.text
        job_id = UUID(submitted.json()["id"])
        stale_at = datetime.now(UTC) - timedelta(minutes=10)
        with factory() as db:
            admitted_job = db.get(TrainingJob, job_id)
            assert admitted_job is not None
            experiment_config = dict(admitted_job.experiment_config)
            db.execute(
                update(TrainingJob)
                .where(TrainingJob.id == job_id)
                .values(
                    status="running",
                    stage="fitting",
                    attempt_count=1,
                    celery_task_id="lost-training-worker-delivery",
                    started_at=stale_at,
                    heartbeat_at=stale_at,
                )
            )
            db.commit()

        dispatch_queued_training_jobs()
        # At-least-once delivery must not claim or fit the same durable job twice.
        celery_app.send_task(
            "mccarthy_api.tasks.training.process_training_job",
            args=[str(job_id)],
            queue="training",
        )
        job = _wait_for_training_job(factory, job_id)
        assert job.status == "succeeded", job.error_code
        assert job.stage == "completed"
        assert job.attempt_count == 2
        assert job.result is not None
        assert set(job.result["partitions"]) == {"train", "test"}
        assert job.artifact_storage_key is not None
        assert job.artifact_size_bytes is not None and job.artifact_size_bytes > 0

        # Submit a second compatible run through the real API and worker. Comparison must
        # consume two independently trained and persisted evaluations, not synthetic fixtures.
        second_submission_payload = {
            **submission_payload,
            "algorithm_id": "random_forest_classifier",
            "algorithm_parameters": {"n_estimators": 50, "max_depth": 5},
        }
        second_csrf = client.get("/auth/csrf").json()["csrf_token"]
        second_submitted = client.post(
            f"/datasets/{dataset_id}/versions/{version_id}/training-jobs",
            headers={"X-CSRF-Token": second_csrf},
            json=second_submission_payload,
        )
        assert second_submitted.status_code == 202, second_submitted.text
        comparison_job_id = UUID(second_submitted.json()["id"])
        comparison_job = _wait_for_training_job(factory, comparison_job_id)
        assert comparison_job.status == "succeeded", comparison_job.error_code
        assert comparison_job.stage == "completed"
        assert comparison_job.artifact_storage_key is not None
        assert comparison_job.artifact_size_bytes is not None

        with factory() as db:
            logs = list(
                db.scalars(
                    select(TrainingJobLog)
                    .where(TrainingJobLog.job_id == job_id)
                    .order_by(TrainingJobLog.id)
                )
            )
        assert [entry.stage for entry in logs] == [
            "queued",
            "loading",
            "preparing",
            "fitting",
            "evaluating",
            "saving",
            "completed",
        ]

        detail = client.get(f"/training-jobs/{job_id}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["status"] == "succeeded"
        assert detail.json()["artifact_available"] is True
        assert "artifact_storage_key" not in detail.json()
        assert detail.json()["experiment_setup"] == {
            "dataset_id": str(dataset_id),
            "dataset_name": "Training worker integration cohort",
            "dataset_version_id": str(version_id),
            "task_type": "classification",
            "target_column": "target",
            "features": [
                {
                    "column": "amount",
                    "missing_strategy": "mean",
                    "fill_value": "0",
                    "encoding": "one_hot",
                    "ordinal_categories": [],
                },
                {
                    "column": "region",
                    "missing_strategy": "most_frequent",
                    "fill_value": "0",
                    "encoding": "one_hot",
                    "ordinal_categories": [],
                },
            ],
            "remove_duplicates": False,
            "train_percent": 70.0,
            "validation_percent": 0.0,
            "test_percent": 30.0,
            "random_seed": 42,
            "stratify": True,
            "matrix_format": "auto",
            "algorithm_id": "logistic_regression",
            "algorithm_parameters": {
                "C": 1.0,
                "solver": "lbfgs",
                "max_iter": 1000,
                "class_weight": None,
            },
        }

        compare_response = client.post(
            "/training-jobs/compare",
            headers={"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]},
            json={"job_ids": [str(job_id), str(comparison_job_id)]},
        )
        assert compare_response.status_code == 200, compare_response.text
        assert compare_response.headers["cache-control"] == "private, no-store"
        comparison = compare_response.json()
        assert comparison["primary_partition"] == "test"
        assert comparison["context"]["dataset_version_id"] == str(version_id)
        assert comparison["context"]["target_column"] == "target"
        assert len(comparison["runs"]) == 2
        assert [item["algorithm_id"] for item in comparison["runs"]] == [
            "logistic_regression",
            "random_forest_classifier",
        ]
        assert "accuracy" in comparison["runs"][0]["partitions"]["test"]["metrics"]
        assert "curves" not in comparison["runs"][0]["partitions"]["test"]
        assert "artifact_storage_key" not in comparison["runs"][0]

        with factory() as db:
            persisted_comparison_job = db.get(TrainingJob, comparison_job_id)
            assert persisted_comparison_job is not None
            compatible_config = dict(persisted_comparison_job.experiment_config)
            persisted_comparison_job.experiment_config = {
                **compatible_config,
                "random_seed": 43,
            }
            db.commit()
        incompatible_comparison = client.post(
            "/training-jobs/compare",
            headers={"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]},
            json={"job_ids": [str(job_id), str(comparison_job_id)]},
        )
        assert incompatible_comparison.status_code == 422, incompatible_comparison.text
        assert incompatible_comparison.json()["error"]["code"] == "comparison_context_mismatch"
        with factory() as db:
            persisted_comparison_job = db.get(TrainingJob, comparison_job_id)
            assert persisted_comparison_job is not None
            persisted_comparison_job.experiment_config = compatible_config
            db.commit()

        foreign_comparison = other_client.post(
            "/training-jobs/compare",
            headers={"X-CSRF-Token": other_client.get("/auth/csrf").json()["csrf_token"]},
            json={"job_ids": [str(job_id), str(comparison_job_id)]},
        )
        assert foreign_comparison.status_code == 404

        anonymous_client = httpx.Client(base_url=api_url, timeout=30)
        try:
            anonymous_csrf = anonymous_client.get("/auth/csrf").json()["csrf_token"]
            anonymous_comparison = anonymous_client.post(
                "/training-jobs/compare",
                headers={"X-CSRF-Token": anonymous_csrf},
                json={"job_ids": [str(job_id), str(comparison_job_id)]},
            )
            assert anonymous_comparison.status_code == 401
        finally:
            anonymous_client.close()

        owner_jobs = client.get("/training-jobs", params={"limit": 2, "offset": 0})
        assert owner_jobs.status_code == 200, owner_jobs.text
        assert owner_jobs.json()["total"] == 2
        assert {item["id"] for item in owner_jobs.json()["items"]} == {
            str(job_id),
            str(comparison_job_id),
        }
        other_jobs = other_client.get("/training-jobs")
        assert other_jobs.status_code == 200, other_jobs.text
        assert other_jobs.json()["items"] == []
        foreign_detail = other_client.get(f"/training-jobs/{job_id}")
        assert foreign_detail.status_code == 404
        logs_response = client.get(
            f"/training-jobs/{job_id}/logs", params={"after": 0, "limit": 50}
        )
        assert logs_response.status_code == 200, logs_response.text
        assert logs_response.json()["next_cursor"] == logs[-1].id
        assert logs_response.json()["items"][-1]["stage"] == "completed"

        exhausted_job_id = uuid4()
        with factory() as db:
            db.add(
                TrainingJob(
                    id=exhausted_job_id,
                    owner_id=owner_id,
                    dataset_version_id=version_id,
                    status="running",
                    stage="fitting",
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config=experiment_config,
                    matrix_format=job.matrix_format,
                    memory_estimate_bytes=job.memory_estimate_bytes,
                    memory_budget_bytes=job.memory_budget_bytes,
                    train_rows=job.train_rows,
                    generated_feature_count=job.generated_feature_count,
                    attempt_count=settings.training_max_attempts,
                    celery_task_id="exhausted-training-worker-delivery",
                    started_at=stale_at,
                    heartbeat_at=stale_at,
                )
            )
            db.commit()
        dispatch_queued_training_jobs()
        exhausted_job = _wait_for_training_job(factory, exhausted_job_id)
        assert exhausted_job.status == "failed"
        assert exhausted_job.stage == "failed"
        assert exhausted_job.error_code == "worker_lost"

        from mccarthy_api.tasks.training import (
            _claim_job,
            _finish_cancelled,
            _heartbeat,
            _retry_or_fail,
        )

        retry_job_id = uuid4()
        with factory() as db:
            db.add(
                TrainingJob(
                    id=retry_job_id,
                    owner_id=owner_id,
                    dataset_version_id=version_id,
                    status="queued",
                    next_attempt_at=datetime.now(UTC) + timedelta(minutes=5),
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config=experiment_config,
                    matrix_format=job.matrix_format,
                    memory_estimate_bytes=job.memory_estimate_bytes,
                    memory_budget_bytes=job.memory_budget_bytes,
                    train_rows=job.train_rows,
                    generated_feature_count=job.generated_feature_count,
                )
            )
            db.commit()
        with factory() as db:
            retry_job = db.scalar(
                select(TrainingJob).where(TrainingJob.id == retry_job_id).with_for_update()
            )
            assert retry_job is not None
            retry_job.next_attempt_at = datetime.now(UTC)
            retry_created_at = datetime.now(UTC)
            db.flush()
            claimed_retry = _claim_job(db, retry_job_id, "retry-before-cancel", settings)
        assert claimed_retry is not None
        _retry_or_fail(
            factory, claimed_retry, "retry-before-cancel", settings, "storage_unavailable"
        )
        with factory() as db:
            retry_job = db.get(TrainingJob, retry_job_id)
            assert retry_job is not None
            assert retry_job.status == "queued"
            assert retry_job.attempt_count == 1
            retry_delay = (retry_job.next_attempt_at - retry_created_at).total_seconds()
            assert 14 <= retry_delay <= 18

        running_cancel_job_id = uuid4()
        with factory() as db:
            db.add(
                TrainingJob(
                    id=running_cancel_job_id,
                    owner_id=owner_id,
                    dataset_version_id=version_id,
                    status="running",
                    stage="fitting",
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config=experiment_config,
                    matrix_format=job.matrix_format,
                    memory_estimate_bytes=job.memory_estimate_bytes,
                    memory_budget_bytes=job.memory_budget_bytes,
                    train_rows=job.train_rows,
                    generated_feature_count=job.generated_feature_count,
                    attempt_count=1,
                    celery_task_id="running-cancellation-delivery",
                    started_at=datetime.now(UTC),
                    heartbeat_at=datetime.now(UTC),
                )
            )
            db.commit()

        cancel_retry = client.post(
            f"/training-jobs/{retry_job_id}/cancel",
            headers={"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]},
        )
        assert cancel_retry.status_code == 200, cancel_retry.text
        assert cancel_retry.json()["status"] == "cancelled"
        assert cancel_retry.json()["stage"] == "cancelled"

        cancel_running = client.post(
            f"/training-jobs/{running_cancel_job_id}/cancel",
            headers={"X-CSRF-Token": client.get("/auth/csrf").json()["csrf_token"]},
        )
        assert cancel_running.status_code == 200, cancel_running.text
        assert cancel_running.json()["status"] == "running"
        assert cancel_running.json()["cancel_requested"] is True
        assert _heartbeat(factory, running_cancel_job_id, "running-cancellation-delivery") is True
        _finish_cancelled(factory, running_cancel_job_id, "running-cancellation-delivery")
        cancelled_detail = client.get(f"/training-jobs/{running_cancel_job_id}")
        assert cancelled_detail.status_code == 200, cancelled_detail.text
        assert cancelled_detail.json()["status"] == "cancelled"

        impact_response = client.get(f"/datasets/{dataset_id}/deletion-impact")
        assert impact_response.status_code == 200, impact_response.text
        impact = impact_response.json()
        assert impact["blockers"] == []
        assert impact["training_jobs"]["succeeded"] == 2
        assert impact["training_jobs"]["failed"] == 1
        assert impact["training_jobs"]["cancelled"] == 2
        artifact_impact = next(
            item for item in impact["files_by_kind"] if item["kind"] == "model_artifact"
        )
        assert artifact_impact["file_count"] == 4
        assert artifact_impact["total_bytes"] == (
            job.artifact_size_bytes + comparison_job.artifact_size_bytes
        )
        csrf = client.get("/auth/csrf").json()["csrf_token"]
        deleted = client.delete(
            f"/datasets/{dataset_id}",
            params={"cascade": "true", "impact_token": impact["impact_token"]},
            headers={"X-CSRF-Token": csrf},
        )
        assert deleted.status_code == 202, deleted.text
        assert deleted.json()["files_queued"] == 6
        entries = _wait_for_training_storage_deletions(
            factory, version_id, [job_id, comparison_job_id], 6
        )
        assert len(entries) == 6
        assert sum(entry.file_kind == "model_artifact" for entry in entries) == 4
        assert all(entry.status == "done" for entry in entries)
    finally:
        if other_client is not None:
            other_client.close()
        if client is not None:
            client.close()
        try:
            with factory() as db:
                source_ids = [value for value in (version_id, job_id) if value is not None]
                if comparison_job_id is not None:
                    source_ids.append(comparison_job_id)
                if source_ids:
                    db.execute(
                        delete(StorageDeletion).where(StorageDeletion.source_id.in_(source_ids))
                    )
                user = db.get(User, owner_id)
                if user is not None:
                    db.delete(user)
                other_user = db.get(User, other_owner_id)
                if other_user is not None:
                    db.delete(other_user)
                db.commit()
        finally:
            engine.dispose()

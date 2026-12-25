"""Real PostgreSQL, Redis, and Parquet coverage for experiment preparation."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from ipaddress import IPv6Address
from pathlib import Path
from uuid import UUID, uuid4

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from redis import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.rate_limits import pseudonymize_email
from mccarthy_api.app import create_app
from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob
from mccarthy_api.datasets.storage import resolve_storage_path

pytestmark = pytest.mark.integration
PASSWORD = "a correct horse battery staple 2026"


def _new_ip() -> str:
    return str(IPv6Address(uuid4().int))


def _settings(storage_root: Path):
    return get_settings().model_copy(
        update={
            "app_env": "development",
            "session_cookie_secure": False,
            "storage_root": storage_root,
            "storage_min_free_mb": 1,
        }
    )


def _sign_in(client: TestClient, email: str, display_name: str) -> None:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    registered = client.post(
        "/auth/register",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "display_name": display_name, "password": PASSWORD},
    )
    assert registered.status_code == 200, registered.text

    csrf = client.get("/auth/csrf").json()["csrf_token"]
    logged_in = client.post(
        "/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "password": PASSWORD},
    )
    assert logged_in.status_code == 200, logged_in.text


def _post_with_csrf(client: TestClient, endpoint: str, payload: dict) -> Response:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(
        endpoint,
        headers={"X-CSRF-Token": csrf},
        json=payload,
    )


def _seed_ready_dataset(settings, email: str) -> tuple[UUID, UUID, UUID]:
    """Create an immutable ready snapshot and a second, processing version."""
    rows = [
        {
            "amount": float(index),
            "region": "north" if index % 2 else "south",
            "target": "yes" if index % 2 else "no",
        }
        for index in range(40)
    ]
    rows.extend(
        [
            rows[0].copy(),
            {"amount": 40.0, "region": "north", "target": None},
            {"amount": None, "region": "south", "target": "no"},
        ]
    )
    frame = pd.DataFrame(rows)
    profile = {
        "columns": [
            {
                "name": "amount",
                "type": "float",
                "null_count": 1,
                "distinct_count": 41,
                "distinct_count_lower_bound": 41,
                "examples": [],
            },
            {
                "name": "region",
                "type": "string",
                "null_count": 0,
                "distinct_count": 2,
                "distinct_count_lower_bound": 2,
                "examples": [],
            },
            {
                "name": "target",
                "type": "string",
                "null_count": 1,
                "distinct_count": 2,
                "distinct_count_lower_bound": 2,
                "examples": [],
            },
        ]
    }

    engine = create_database_engine(settings)
    try:
        with Session(engine) as db:
            owner = db.scalar(select(User).where(User.email == email))
            assert owner is not None
            dataset = Dataset(owner_id=owner.id, name="Experiment integration cohort")
            db.add(dataset)
            db.flush()

            version_id = uuid4()
            parquet_key = f"parquet/{owner.id}/{dataset.id}/{version_id}/snapshot.parquet"
            parquet_path = resolve_storage_path(settings, parquet_key)
            parquet_path.parent.mkdir(parents=True, exist_ok=True)
            pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), parquet_path)

            raw_key = f"raw/{owner.id}/{dataset.id}/{version_id}.csv"
            raw_bytes = b"amount,region,target\n"
            version = DatasetVersion(
                id=version_id,
                dataset_id=dataset.id,
                version_number=1,
                original_filename="experiment.csv",
                source_format="csv",
                raw_storage_key=raw_key,
                raw_size_bytes=len(raw_bytes),
                raw_sha256=hashlib.sha256(raw_bytes).hexdigest(),
                parquet_storage_key=parquet_key,
                parquet_size_bytes=parquet_path.stat().st_size,
                status="ready",
                row_count=len(frame),
                column_count=len(frame.columns),
                profile=profile,
                completed_at=datetime.now(UTC),
            )
            processing_version = DatasetVersion(
                id=uuid4(),
                dataset_id=dataset.id,
                version_number=2,
                original_filename="processing.csv",
                source_format="csv",
                raw_storage_key=f"raw/{owner.id}/{dataset.id}/processing.csv",
                raw_size_bytes=len(raw_bytes),
                raw_sha256=hashlib.sha256(raw_bytes).hexdigest(),
                status="processing",
            )
            db.add_all([version, processing_version])
            dataset_id = dataset.id
            processing_version_id = processing_version.id
            db.commit()
        return dataset_id, version_id, processing_version_id
    finally:
        engine.dispose()


def _cleanup(settings, emails: list[str], ips: list[str]) -> None:
    engine = create_database_engine(settings)
    redis_client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    try:
        with Session(engine) as db:
            users = list(db.scalars(select(User).where(User.email.in_(emails))))
            user_ids = [user.id for user in users]
            if user_ids:
                db.execute(delete(Dataset).where(Dataset.owner_id.in_(user_ids)))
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


def test_experiment_preview_uses_real_services_and_enforces_owner_boundary(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path / "experiment-preview-storage")
    owner_email = f"experiment-owner-{uuid4().hex}@example.test"
    other_email = f"experiment-other-{uuid4().hex}@example.test"
    owner_ip, other_ip, anonymous_ip = _new_ip(), _new_ip(), _new_ip()
    ports = (8211, 8212, 8213)

    try:
        with (
            TestClient(create_app(settings=settings), client=(owner_ip, ports[0])) as owner,
            TestClient(create_app(settings=settings), client=(other_ip, ports[1])) as other,
            TestClient(create_app(settings=settings), client=(anonymous_ip, ports[2])) as anonymous,
        ):
            _sign_in(owner, owner_email, "Experiment Owner")
            _sign_in(other, other_email, "Different Owner")
            dataset_id, version_id, processing_version_id = _seed_ready_dataset(
                settings, owner_email
            )
            endpoint = f"/datasets/{dataset_id}/versions/{version_id}/experiment-preview"
            payload = {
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
                "remove_duplicates": True,
                "train_percent": 70,
                "validation_percent": 0,
                "test_percent": 30,
                "random_seed": 42,
                "stratify": True,
                "matrix_format": "auto",
            }

            preview = _post_with_csrf(owner, endpoint, payload)
            assert preview.status_code == 200, preview.text
            body = preview.json()
            assert preview.headers["cache-control"] == "no-store"
            assert body["dataset_rows"] == 43
            assert body["duplicate_rows_removed"] == 1
            assert body["target_rows_removed"] == 1
            assert body["usable_rows"] == 41
            assert sum(body["split_rows"].values()) == 41
            assert body["matrix_shape"]["train"] is not None
            assert body["training_only_fit"] is True
            assert body["estimator_fitted"] is False
            assert body["training_preview"]

            # The route is authenticated and must not disclose a foreign dataset.
            assert _post_with_csrf(anonymous, endpoint, payload).status_code == 401
            assert _post_with_csrf(other, endpoint, payload).status_code == 404

            # A known non-ready version cannot enter preparation.
            processing_endpoint = (
                f"/datasets/{dataset_id}/versions/{processing_version_id}/experiment-preview"
            )
            not_ready = _post_with_csrf(owner, processing_endpoint, payload)
            assert not_ready.status_code == 409, not_ready.text
            assert not_ready.json()["error"]["code"] == "dataset_not_ready"

            # The endpoint rejects a regression task with a categorical target.
            invalid_target = {**payload, "task_type": "regression"}
            rejected = _post_with_csrf(owner, endpoint, invalid_target)
            assert rejected.status_code == 422, rejected.text
            assert rejected.json()["error"]["code"] == "invalid_target_type"

            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    assert db.scalar(select(func.count()).select_from(Dataset)) == 1
                    assert db.scalar(select(func.count()).select_from(DatasetVersion)) == 2
            finally:
                engine.dispose()
    finally:
        _cleanup(settings, [owner_email, other_email], [owner_ip, other_ip, anonymous_ip])


def test_training_submission_persists_atomically_and_enforces_owner_and_queue_limits(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path / "training-job-storage").model_copy(
        update={"max_queued_jobs_per_user": 1, "max_queued_training_jobs": 2}
    )
    owner_email = f"training-owner-{uuid4().hex}@example.test"
    other_email = f"training-other-{uuid4().hex}@example.test"
    third_email = f"training-third-{uuid4().hex}@example.test"
    owner_ip, other_ip, third_ip, anonymous_ip = (
        _new_ip(),
        _new_ip(),
        _new_ip(),
        _new_ip(),
    )
    ports = (8221, 8222, 8223, 8224)

    try:
        owner_app = create_app(settings=settings)
        with (
            TestClient(owner_app, client=(owner_ip, ports[0])) as owner,
            TestClient(create_app(settings=settings), client=(other_ip, ports[1])) as other,
            TestClient(create_app(settings=settings), client=(third_ip, ports[2])) as third,
            TestClient(create_app(settings=settings), client=(anonymous_ip, ports[3])) as anonymous,
        ):
            _sign_in(owner, owner_email, "Training Job Owner")
            _sign_in(other, other_email, "Training Job Other")
            _sign_in(third, third_email, "Training Job Third")
            owner_dataset, owner_version, _ = _seed_ready_dataset(settings, owner_email)
            other_dataset, other_version, _ = _seed_ready_dataset(settings, other_email)
            third_dataset, third_version, _ = _seed_ready_dataset(settings, third_email)

            def submission_payload() -> dict[str, object]:
                return {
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
                    "remove_duplicates": True,
                    "train_percent": 70,
                    "validation_percent": 0,
                    "test_percent": 30,
                    "random_seed": 42,
                    "stratify": True,
                    "matrix_format": "auto",
                    "algorithm_id": "logistic_regression",
                    "algorithm_parameters": {"C": 2.0},
                }

            owner_endpoint = f"/datasets/{owner_dataset}/versions/{owner_version}/training-jobs"
            owner_response = _post_with_csrf(owner, owner_endpoint, submission_payload())
            assert owner_response.status_code == 202, owner_response.text
            owner_job = owner_response.json()
            assert owner_job["status"] == "queued"
            assert owner_job["algorithm_id"] == "logistic_regression"
            assert owner_job["matrix_format"] == "dense"
            assert owner_job["memory_estimate_bytes"] <= owner_job["memory_budget_bytes"]
            assert owner_job["train_rows"] > 0

            # A queued job consumes one owner slot, and foreign/anonymous callers cannot enqueue
            # against another user's immutable dataset version.
            owner_full = _post_with_csrf(owner, owner_endpoint, submission_payload())
            assert owner_full.status_code == 429
            assert owner_full.json()["error"]["code"] == "user_queue_full"
            assert (
                _post_with_csrf(anonymous, owner_endpoint, submission_payload()).status_code == 401
            )
            assert _post_with_csrf(other, owner_endpoint, submission_payload()).status_code == 404

            other_endpoint = f"/datasets/{other_dataset}/versions/{other_version}/training-jobs"
            other_response = _post_with_csrf(other, other_endpoint, submission_payload())
            assert other_response.status_code == 202, other_response.text
            other_job = other_response.json()

            # The global cap is enforced under a PostgreSQL advisory transaction lock.
            third_endpoint = f"/datasets/{third_dataset}/versions/{third_version}/training-jobs"
            global_full = _post_with_csrf(third, third_endpoint, submission_payload())
            assert global_full.status_code == 429
            assert global_full.json()["error"]["code"] == "queue_full"
            assert global_full.headers["retry-after"] == "30"

            # PostgreSQL stores the durable outbox entry and its exact reviewed configuration;
            # Celery publication is deliberately activated with the CP5 worker task.
            assert owner_app.state.redis.ping()
            engine = create_database_engine(settings)
            try:
                with Session(engine) as db:
                    persisted = list(
                        db.scalars(
                            select(TrainingJob).where(
                                TrainingJob.id.in_([owner_job["id"], other_job["id"]])
                            )
                        )
                    )
                    assert len(persisted) == 2
                    by_id = {str(job.id): job for job in persisted}
                    saved_owner_job = by_id[owner_job["id"]]
                    assert saved_owner_job.owner_id != by_id[other_job["id"]].owner_id
                    assert saved_owner_job.dataset_version_id == owner_version
                    assert saved_owner_job.algorithm_parameters["C"] == 2.0
                    assert saved_owner_job.algorithm_parameters["max_iter"] == 1_000
                    assert saved_owner_job.experiment_config["target_column"] == "target"
                    assert saved_owner_job.status == "queued"
                    assert saved_owner_job.last_dispatched_at is None
            finally:
                engine.dispose()
    finally:
        _cleanup(
            settings,
            [owner_email, other_email, third_email],
            [owner_ip, other_ip, third_ip, anonymous_ip],
        )

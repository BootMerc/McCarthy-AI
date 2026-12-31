"""Real PostgreSQL/API coverage for registration, concurrency and owner isolation."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import io
import json
import os
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.passwords import hash_password
from mccarthy_api.app import create_app
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings
from mccarthy_api.core.storage_accounting import owner_storage_usage_bytes
from mccarthy_api.datasets.models import Dataset, DatasetVersion, StorageDeletion, TrainingJob
from mccarthy_api.datasets.reconcile import _referenced_keys
from mccarthy_api.datasets.storage import (
    StorageUnavailable,
    remove_storage_key,
    resolve_storage_path,
)
from mccarthy_api.deployments.api_key_service import authenticate_deployment_api_key
from mccarthy_api.deployments.models import Deployment, DeploymentAPIKey, DeploymentAPIKeyEvent
from mccarthy_api.registry.models import Model, ModelVersion
from mccarthy_ml.artifacts import save_model_artifact
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    FeaturePreparation,
    SplitPreparation,
)
from mccarthy_ml.training import run_training_evaluation

pytestmark = pytest.mark.integration


def _login(client: httpx.Client, email: str, password: str) -> None:
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/auth/login",
        headers={"X-CSRF-Token": csrf},
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text


def _upload_dataset(client: httpx.Client) -> tuple[UUID, UUID]:
    csv_lines = ["amount,region,target"]
    csv_lines.extend(
        f"{float(index)},{'north' if index % 2 else 'south'},{'yes' if index % 2 else 'no'}"
        for index in range(80)
    )
    csrf = client.get("/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/datasets",
        headers={"X-CSRF-Token": csrf},
        data={"name": "Model registry integration cohort"},
        files={"file": ("registry.csv", ("\n".join(csv_lines) + "\n").encode(), "text/csv")},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return UUID(body["dataset"]["id"]), UUID(body["version"]["id"])


def _wait_for_ingestion(factory, version_id: UUID, timeout_seconds: int = 90) -> None:
    import time as time_module

    from mccarthy_api.datasets.models import IngestionJob

    deadline = time_module.monotonic() + timeout_seconds
    while time_module.monotonic() < deadline:
        with factory() as db:
            job = db.scalar(
                select(IngestionJob).where(IngestionJob.dataset_version_id == version_id)
            )
            version = db.get(DatasetVersion, version_id)
            if job is not None and job.status in {"succeeded", "failed"}:
                assert job.status == "succeeded", job.error_code
                assert version is not None and version.status == "ready"
                return
        time_module.sleep(0.25)
    raise AssertionError(
        "Dataset ingestion did not finish before registry integration test timeout."
    )


def _wait_for_bundle_cleanup(storage_root: Path, timeout_seconds: float = 5.0) -> None:
    """Wait for API-side post-send cleanup after the client receives the final bytes."""
    downloads_dir = storage_root / ".downloads"
    deadline = time.monotonic() + timeout_seconds
    while True:
        remaining_archives = list(downloads_dir.glob("model-bundle-*.zip"))
        if not remaining_archives:
            return
        if time.monotonic() >= deadline:
            raise AssertionError(
                "Model bundle archives remained after the API response cleanup deadline: "
                f"{remaining_archives}"
            )
        # Uvicorn can make the final bytes readable before its ASGI task resumes to unlink.
        time.sleep(0.01)


def _delete_with_impact(client: httpx.Client, path: str, impact_token: str) -> httpx.Response:
    """Send one CSRF-protected, explicitly confirmed resource cascade."""
    csrf_token = client.get("/auth/csrf").json()["csrf_token"]
    return client.delete(
        path,
        params={"cascade": "true", "impact_token": impact_token},
        headers={"X-CSRF-Token": csrf_token},
    )


def _post_with_csrf(
    client: httpx.Client, path: str, payload: dict[str, object] | None = None
) -> httpx.Response:
    """Send one authenticated JSON mutation with the current session's CSRF token."""
    csrf_token = client.get("/auth/csrf").json()["csrf_token"]
    return client.post(path, headers={"X-CSRF-Token": csrf_token}, json=payload)


def _wait_for_storage_purge(
    factory,
    settings,
    storage_keys: list[str],
    timeout_seconds: int = 45,
) -> None:
    """Wait for the real ingest worker to finish journaled artifact and source-file cleanup."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with factory() as db:
            entries = list(
                db.scalars(
                    select(StorageDeletion).where(StorageDeletion.storage_key.in_(storage_keys))
                )
            )
            completed = {entry.storage_key for entry in entries if entry.status == "done"}
        files_missing = all(
            not resolve_storage_path(settings, key).exists() for key in storage_keys
        )
        if completed == set(storage_keys) and files_missing:
            return
        time.sleep(0.25)
    raise AssertionError("The real ingest worker did not finish the confirmed deletion purge.")


def test_model_registry_registration_is_owner_scoped_and_concurrency_safe() -> None:
    settings = get_settings()
    api_url = os.environ.get("API_PROXY_TARGET")
    assert api_url, "The isolated stack test must set API_PROXY_TARGET to the running API."
    engine = create_database_engine(settings)
    factory = create_session_factory(engine)
    owner_id = uuid4()
    other_owner_id = uuid4()
    email = f"model-registry-{owner_id.hex}@example.test"
    other_email = f"model-registry-other-{other_owner_id.hex}@example.test"
    password = "a correct horse battery staple 2026"
    dataset_id: UUID | None = None
    dataset_version_id: UUID | None = None
    model_id: UUID | None = None
    deployment_id: UUID | None = None
    api_key_ids: list[UUID] = []
    retained_api_key_ids: list[UUID] = []
    experiment_api_key_ids: list[UUID] = []
    run_ids: list[UUID] = []
    failed_run_id: UUID | None = None
    running_run_id: UUID | None = None
    owner_client: httpx.Client | None = None
    other_client: httpx.Client | None = None
    generated_storage_keys: list[str] = []

    try:
        owner_client = httpx.Client(base_url=api_url, timeout=45)
        other_client = httpx.Client(base_url=api_url, timeout=45)
        with factory() as db:
            db.add(
                User(
                    id=owner_id,
                    email=email,
                    display_name="Model Registry Test Owner",
                    password_hash=hash_password(password),
                )
            )
            db.add(
                User(
                    id=other_owner_id,
                    email=other_email,
                    display_name="Model Registry Isolation Owner",
                    password_hash=hash_password(password),
                )
            )
            db.commit()

        _login(owner_client, email, password)
        _login(other_client, other_email, password)
        dataset_id, dataset_version_id = _upload_dataset(owner_client)
        _wait_for_ingestion(factory, dataset_version_id)

        frame = pd.DataFrame(
            {
                "amount": range(80),
                "region": ["north" if index % 2 else "south" for index in range(80)],
                "target": ["yes" if index % 2 else "no" for index in range(80)],
            }
        )
        config = ExperimentPreviewConfig(
            task_type="classification",
            target_column="target",
            features=(
                FeaturePreparation("amount", "numeric", "mean"),
                FeaturePreparation("region", "categorical", "most_frequent"),
            ),
            split=SplitPreparation(
                train_percent=70,
                validation_percent=0,
                test_percent=30,
                random_seed=42,
                stratify=True,
            ),
            matrix_format="dense",
        )
        training_result = run_training_evaluation(
            frame, config, "logistic_regression", {"C": 1.0}, n_jobs=1
        )
        experiment_config: dict[str, object] = {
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
            "matrix_format": "dense",
        }
        now = datetime.now(UTC)
        for _ in range(3):
            job_id = uuid4()
            storage_key = f"artifacts/{owner_id}/{job_id}/model.skops"
            artifact_path = resolve_storage_path(settings, storage_key)
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            save_model_artifact(
                training_result.fitted_pipeline,
                artifact_path,
                algorithm_id=training_result.algorithm_id,
                task_type=training_result.task_type,
                matrix_format=training_result.matrix_format,
                feature_names=training_result.feature_names,
                verification_features=training_result.verification_features,
            )
            manifest_path = artifact_path.with_name(artifact_path.name + ".manifest.json")
            artifact_total_size = artifact_path.stat().st_size + manifest_path.stat().st_size
            generated_storage_keys.append(storage_key)
            run_ids.append(job_id)
            with factory() as db:
                db.add(
                    TrainingJob(
                        id=job_id,
                        owner_id=owner_id,
                        dataset_version_id=dataset_version_id,
                        status="succeeded",
                        stage="completed",
                        task_type=training_result.task_type,
                        algorithm_id=training_result.algorithm_id,
                        algorithm_parameters={"C": 1.0},
                        experiment_config=experiment_config,
                        matrix_format=training_result.matrix_format,
                        memory_estimate_bytes=16 * 1024 * 1024,
                        memory_budget_bytes=512 * 1024 * 1024,
                        train_rows=training_result.split_rows["train"],
                        generated_feature_count=len(training_result.feature_names),
                        attempt_count=1,
                        started_at=now,
                        completed_at=now,
                        result=training_result.as_dict(),
                        artifact_storage_key=storage_key,
                        artifact_size_bytes=artifact_total_size,
                    )
                )
                db.commit()

        failed_run_id = uuid4()
        with factory() as db:
            db.add(
                TrainingJob(
                    id=failed_run_id,
                    owner_id=owner_id,
                    dataset_version_id=dataset_version_id,
                    status="failed",
                    stage="failed",
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config=experiment_config,
                    matrix_format="dense",
                    memory_estimate_bytes=16 * 1024 * 1024,
                    memory_budget_bytes=512 * 1024 * 1024,
                    train_rows=training_result.split_rows["train"],
                    generated_feature_count=len(training_result.feature_names),
                    attempt_count=1,
                    completed_at=now,
                    error_code="test_failed_run",
                )
            )
            db.commit()

        running_run_id = uuid4()
        with factory() as db:
            db.add(
                TrainingJob(
                    id=running_run_id,
                    owner_id=owner_id,
                    dataset_version_id=dataset_version_id,
                    status="running",
                    stage="fitting",
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config=experiment_config,
                    matrix_format="dense",
                    memory_estimate_bytes=16 * 1024 * 1024,
                    memory_budget_bytes=512 * 1024 * 1024,
                    train_rows=training_result.split_rows["train"],
                    generated_feature_count=len(training_result.feature_names),
                    attempt_count=1,
                    started_at=now,
                    heartbeat_at=now,
                )
            )
            db.commit()

        limits_before = owner_client.get("/system/limits")
        assert limits_before.status_code == 200, limits_before.text
        storage_used_before = limits_before.json()["storage_used_bytes"]

        create_response = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "name": "Customer Conversion Model",
                "description": "Initial registry snapshot",
                "source_training_job_id": str(run_ids[0]),
            },
        )
        assert create_response.status_code == 201, create_response.text
        assert create_response.headers["cache-control"] == "private, no-store"
        created = create_response.json()
        model_id = UUID(created["model"]["id"])
        first_version_id = UUID(created["version"]["id"])
        assert created["model"]["version_count"] == 1
        assert created["version"]["version_number"] == 1
        assert created["version"]["artifact_sha256"]
        assert "artifact_storage_key" not in created["version"]
        assert "storage_root" not in str(created)

        bundle_response = owner_client.get(f"/models/{model_id}/versions/{first_version_id}/bundle")
        assert bundle_response.status_code == 200, bundle_response.text
        assert bundle_response.headers["content-type"] == "application/zip"
        assert bundle_response.headers["cache-control"] == "private, no-store"
        assert bundle_response.headers["x-content-type-options"] == "nosniff"
        assert "customer-conversion-model-v1.zip" in bundle_response.headers["content-disposition"]
        with zipfile.ZipFile(io.BytesIO(bundle_response.content)) as archive:
            assert archive.namelist() == [
                "model.skops",
                "manifest.json",
                "requirements.txt",
                "predict.py",
            ]
            exported_manifest = json.loads(archive.read("manifest.json"))
            assert exported_manifest["sha256"] == created["version"]["artifact_sha256"]
            assert b"TRUSTED_TYPES = frozenset" in archive.read("predict.py")
        _wait_for_bundle_cleanup(settings.storage_root)

        with factory() as db:
            first_version = db.get(ModelVersion, first_version_id)
            assert first_version is not None
            first_model_key = first_version.artifact_storage_key
            assert first_model_key != generated_storage_keys[0]
            copied_artifact = resolve_storage_path(settings, first_model_key)
            source_artifact = resolve_storage_path(settings, generated_storage_keys[0])
            assert copied_artifact.read_bytes() == source_artifact.read_bytes()
        first_manifest_key = f"{first_model_key}.manifest.json"
        assert _referenced_keys(factory, [first_model_key, first_manifest_key]) == {
            first_model_key,
            first_manifest_key,
        }

        # The export endpoint must reject same-size corruption in either persisted file.
        copied_manifest = resolve_storage_path(settings, first_manifest_key)
        original_artifact_bytes = copied_artifact.read_bytes()
        tampered_artifact = bytearray(original_artifact_bytes)
        tampered_artifact[0] ^= 1
        copied_artifact.write_bytes(tampered_artifact)
        try:
            invalid_artifact_bundle = owner_client.get(
                f"/models/{model_id}/versions/{first_version_id}/bundle"
            )
            assert invalid_artifact_bundle.status_code == 409, invalid_artifact_bundle.text
            assert invalid_artifact_bundle.json()["error"]["code"] == "model_bundle_invalid"
        finally:
            copied_artifact.write_bytes(original_artifact_bytes)

        original_manifest_bytes = copied_manifest.read_bytes()
        original_manifest = json.loads(original_manifest_bytes)
        original_digest = original_manifest["sha256"]
        tampered_digest = ("0" if original_digest[0] != "0" else "1") + original_digest[1:]
        tampered_manifest_bytes = original_manifest_bytes.replace(
            original_digest.encode(), tampered_digest.encode(), 1
        )
        assert len(tampered_manifest_bytes) == len(original_manifest_bytes)
        copied_manifest.write_bytes(tampered_manifest_bytes)
        try:
            invalid_manifest_bundle = owner_client.get(
                f"/models/{model_id}/versions/{first_version_id}/bundle"
            )
            assert invalid_manifest_bundle.status_code == 409, invalid_manifest_bundle.text
            assert invalid_manifest_bundle.json()["error"]["code"] == "model_bundle_invalid"
        finally:
            copied_manifest.write_bytes(original_manifest_bytes)

        # Exercise the registration quota using the real API and accounting query. Inflate
        # only this disposable test owner's persisted raw-byte charge; no large file is made.
        with factory() as db:
            dataset_version_row = db.get(DatasetVersion, dataset_version_id)
            assert dataset_version_row is not None
            original_raw_size = dataset_version_row.raw_size_bytes
            current_usage = owner_storage_usage_bytes(db, owner_id)
            quota_bytes = settings.user_storage_quota_mb * 1024 * 1024
            assert current_usage < quota_bytes
            dataset_version_row.raw_size_bytes += quota_bytes - current_usage + 1
            db.commit()
        try:
            quota_response = owner_client.post(
                "/models",
                headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
                json={
                    "name": "Quota Guard Model",
                    "source_training_job_id": str(run_ids[1]),
                },
            )
            assert quota_response.status_code == 413, quota_response.text
            assert quota_response.json()["error"]["code"] == "storage_quota_exceeded"
        finally:
            with factory() as db:
                dataset_version_row = db.get(DatasetVersion, dataset_version_id)
                assert dataset_version_row is not None
                dataset_version_row.raw_size_bytes = original_raw_size
                db.commit()

        duplicate_name = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "name": "CUSTOMER CONVERSION MODEL",
                "source_training_job_id": str(run_ids[1]),
            },
        )
        assert duplicate_name.status_code == 409, duplicate_name.text
        assert duplicate_name.json()["error"]["code"] == "model_name_conflict"

        def append_version(source_run_id: UUID) -> dict[str, object]:
            with httpx.Client(base_url=api_url, timeout=45) as concurrent_client:
                _login(concurrent_client, email, password)
                csrf_token = concurrent_client.get("/auth/csrf").json()["csrf_token"]
                response = concurrent_client.post(
                    f"/models/{model_id}/versions",
                    headers={"X-CSRF-Token": csrf_token},
                    json={"source_training_job_id": str(source_run_id)},
                )
                assert response.status_code == 201, response.text
                return response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            appended = list(pool.map(append_version, run_ids[1:]))
        appended_version_numbers = {item["version"]["version_number"] for item in appended}
        assert appended_version_numbers == {2, 3}

        duplicate_run = owner_client.post(
            f"/models/{model_id}/versions",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"source_training_job_id": str(run_ids[1])},
        )
        assert duplicate_run.status_code == 409, duplicate_run.text
        assert duplicate_run.json()["error"]["code"] == "training_run_already_registered"

        failed_run = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Failed Model", "source_training_job_id": str(failed_run_id)},
        )
        assert failed_run.status_code == 409, failed_run.text
        assert failed_run.json()["error"]["code"] == "training_run_not_succeeded"

        missing_run = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Unknown Model", "source_training_job_id": str(uuid4())},
        )
        assert missing_run.status_code == 404

        model_list = owner_client.get("/models", params={"limit": 10, "offset": 0})
        assert model_list.status_code == 200, model_list.text
        assert model_list.headers["cache-control"] == "private, no-store"
        assert model_list.json()["total"] == 1
        assert model_list.json()["items"][0]["version_count"] == 3
        model_detail = owner_client.get(f"/models/{model_id}")
        assert model_detail.status_code == 200, model_detail.text
        history = owner_client.get(f"/models/{model_id}/versions", params={"limit": 10})
        assert history.status_code == 200, history.text
        assert history.json()["total"] == 3
        assert [item["version_number"] for item in history.json()["items"]] == [3, 2, 1]
        first_version_detail = owner_client.get(f"/models/{model_id}/versions/{first_version_id}")
        assert first_version_detail.status_code == 200, first_version_detail.text
        assert first_version_detail.json()["version_number"] == 1
        assert "artifact_storage_key" not in first_version_detail.json()

        # A deployment is bound to one exact immutable version and remains inactive
        # until its later, schema-derived activation preflight succeeds.
        deployment_version = next(
            item
            for item in history.json()["items"]
            if UUID(item["source_training_job_id"]) == run_ids[2]
        )
        deployment_create = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": deployment_version["id"],
                "name": "Customer Conversion Production",
            },
        )
        assert deployment_create.status_code == 201, deployment_create.text
        assert deployment_create.headers["cache-control"] == "private, no-store"
        deployment_body = deployment_create.json()
        deployment_id = UUID(deployment_body["id"])
        assert deployment_body["model_id"] == str(model_id)
        assert deployment_body["model_name"] == "Customer Conversion Model"
        assert deployment_body["model_version_id"] == deployment_version["id"]
        assert deployment_body["model_version_number"] == deployment_version["version_number"]
        assert deployment_body["status"] == "inactive"
        assert deployment_body["activated_at"] is None
        assert "artifact_storage_key" not in deployment_body
        assert "storage_root" not in str(deployment_body)

        duplicate_deployment = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": deployment_version["id"],
                "name": "customer conversion production",
            },
        )
        assert duplicate_deployment.status_code == 409, duplicate_deployment.text
        assert duplicate_deployment.json()["error"]["code"] == "deployment_name_conflict"

        foreign_deployment = other_client.post(
            "/deployments",
            headers={"X-CSRF-Token": other_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": deployment_version["id"],
                "name": "Foreign deployment",
            },
        )
        assert foreign_deployment.status_code == 404
        unknown_deployment_version = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"model_version_id": str(uuid4()), "name": "Unknown Version"},
        )
        assert unknown_deployment_version.status_code == 404
        assert other_client.get(f"/deployments/{deployment_id}").status_code == 404
        foreign_deployment_list = other_client.get("/deployments")
        assert foreign_deployment_list.status_code == 200, foreign_deployment_list.text
        assert foreign_deployment_list.json()["items"] == []
        deployment_list = owner_client.get("/deployments", params={"limit": 10, "offset": 0})
        assert deployment_list.status_code == 200, deployment_list.text
        assert deployment_list.headers["cache-control"] == "private, no-store"
        assert deployment_list.json()["total"] == 1
        assert deployment_list.json()["items"][0]["id"] == str(deployment_id)
        deployment_detail = owner_client.get(f"/deployments/{deployment_id}")
        assert deployment_detail.status_code == 200, deployment_detail.text
        assert deployment_detail.json()["model_version_id"] == deployment_version["id"]

        # Key plaintext is returned once; PostgreSQL retains only the API_KEY_PEPPER HMAC.
        key_create = _post_with_csrf(
            owner_client,
            f"/deployments/{deployment_id}/api-keys",
            {"label": "Release automation"},
        )
        assert key_create.status_code == 201, key_create.text
        assert key_create.headers["cache-control"] == "no-store"
        first_key_body = key_create.json()
        first_key_id = UUID(first_key_body["id"])
        first_key_token = first_key_body["key"]
        api_key_ids.append(first_key_id)
        assert first_key_body["status"] == "active"
        assert first_key_body["label"] == "Release automation"
        assert first_key_body["prefix"] in first_key_token
        assert len(first_key_token.rsplit("_", maxsplit=1)[1]) == 64

        prediction_path = f"/v1/deployments/{deployment_id}/predict"
        # Browser cookies do not authenticate the public inference route. It requires
        # the deployment-specific Bearer token, even for an already signed-in owner.
        missing_prediction_key = owner_client.post(
            prediction_path, json={"amount": 12.5, "region": "north"}
        )
        assert missing_prediction_key.status_code == 401, missing_prediction_key.text
        assert missing_prediction_key.json()["error"]["code"] == "api_key_invalid"
        invalid_prediction_key = owner_client.post(
            prediction_path,
            headers={"Authorization": "Bearer mk_invalid"},
            json={"amount": 12.5, "region": "north"},
        )
        assert invalid_prediction_key.status_code == 401

        inactive_prediction = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "region": "north"},
        )
        assert inactive_prediction.status_code == 409, inactive_prediction.text
        assert inactive_prediction.json()["error"]["code"] == "deployment_inactive"

        activated = _post_with_csrf(owner_client, f"/deployments/{deployment_id}/activate")
        assert activated.status_code == 200, activated.text
        assert activated.headers["cache-control"] == "private, no-store"
        assert activated.json()["status"] == "active"
        assert activated.json()["activated_at"] is not None
        activated_again = _post_with_csrf(owner_client, f"/deployments/{deployment_id}/activate")
        assert activated_again.status_code == 200, activated_again.text
        assert activated_again.json()["status"] == "active"

        prediction = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "region": "north"},
        )
        assert prediction.status_code == 200, prediction.text
        assert prediction.headers["cache-control"] == "no-store"
        prediction_body = prediction.json()
        assert prediction_body["deployment_id"] == str(deployment_id)
        assert prediction_body["model_version_id"] == deployment_version["id"]
        assert prediction_body["prediction"] in {"no", "yes"}
        assert prediction_body["score_type"] == "probability"
        assert {score["label"] for score in prediction_body["scores"]} == {"no", "yes"}
        assert all(0 <= score["score"] <= 1 for score in prediction_body["scores"])

        invalid_feature_names = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "unknown": "north"},
        )
        assert invalid_feature_names.status_code == 422
        assert invalid_feature_names.json()["error"]["code"] == "prediction_features_invalid"
        invalid_feature_type = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": "12.5", "region": "north"},
        )
        assert invalid_feature_type.status_code == 422
        assert invalid_feature_type.json()["error"]["code"] == "prediction_feature_type_invalid"
        overlong_feature = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "region": "x" * 257},
        )
        assert overlong_feature.status_code == 422
        assert overlong_feature.json()["error"]["code"] == "prediction_string_too_long"
        oversized_body = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "region": "x" * 70_000},
        )
        assert oversized_body.status_code == 413
        assert oversized_body.json()["error"]["code"] == "prediction_body_too_large"

        with factory() as db:
            stored_key = db.get(DeploymentAPIKey, first_key_id)
            assert stored_key is not None
            expected_digest = hmac.new(
                settings.api_key_pepper.get_secret_value().encode("utf-8"),
                first_key_token.encode("ascii"),
                hashlib.sha256,
            ).digest()
            assert stored_key.key_digest == expected_digest
            assert len(stored_key.key_digest) == 32
            assert authenticate_deployment_api_key(db, first_key_token, settings) is stored_key
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKeyEvent.id)).where(
                        DeploymentAPIKeyEvent.api_key_id == first_key_id,
                        DeploymentAPIKeyEvent.event_type == "created",
                    )
                )
                == 1
            )

        key_list = owner_client.get(f"/deployments/{deployment_id}/api-keys")
        assert key_list.status_code == 200, key_list.text
        assert key_list.headers["cache-control"] == "private, no-store"
        assert first_key_token not in json.dumps(key_list.json())
        assert "key_digest" not in json.dumps(key_list.json())
        assert other_client.get(f"/deployments/{deployment_id}/api-keys").status_code == 404
        missing_key_revoke = _post_with_csrf(
            owner_client,
            f"/deployments/{deployment_id}/api-keys/{uuid4()}/revoke",
        )
        assert missing_key_revoke.status_code == 404
        foreign_key_create = _post_with_csrf(
            other_client,
            f"/deployments/{deployment_id}/api-keys",
            {"label": "Foreign key"},
        )
        assert foreign_key_create.status_code == 404

        # Fill the configured active-key allowance and verify creation is bounded.
        remaining_key_ids: list[UUID] = []
        remaining_key_tokens: list[str] = []
        usable_deployment_token: str | None = None
        for index in range(1, settings.api_keys_max_per_deployment):
            additional_key = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys",
                {"label": f"Automation {index}"},
            )
            assert additional_key.status_code == 201, additional_key.text
            remaining_key_ids.append(UUID(additional_key.json()["id"]))
            remaining_key_tokens.append(additional_key.json()["key"])
            api_key_ids.append(remaining_key_ids[-1])

        over_limit_key = _post_with_csrf(
            owner_client,
            f"/deployments/{deployment_id}/api-keys",
            {"label": "Over limit"},
        )
        assert over_limit_key.status_code == 409, over_limit_key.text
        assert over_limit_key.json()["error"]["code"] == "api_key_limit_reached"

        if settings.api_key_rotation_grace_hours > 0:
            full_rotation = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys/{first_key_id}/rotate",
            )
            assert full_rotation.status_code == 409, full_rotation.text
            assert full_rotation.json()["error"]["code"] == "api_key_limit_reached"

        with factory() as db:
            assert authenticate_deployment_api_key(db, first_key_token, settings) is not None
        revoked = _post_with_csrf(
            owner_client,
            f"/deployments/{deployment_id}/api-keys/{first_key_id}/revoke",
        )
        assert revoked.status_code == 200, revoked.text
        assert revoked.headers["cache-control"] == "no-store"
        assert revoked.json()["status"] == "revoked"
        with factory() as db:
            assert authenticate_deployment_api_key(db, first_key_token, settings) is None
        revoked_prediction_key = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {first_key_token}"},
            json={"amount": 12.5, "region": "north"},
        )
        assert revoked_prediction_key.status_code == 401
        assert revoked_prediction_key.json()["error"]["code"] == "api_key_invalid"
        repeated_revoke = _post_with_csrf(
            owner_client,
            f"/deployments/{deployment_id}/api-keys/{first_key_id}/revoke",
        )
        assert repeated_revoke.status_code == 200, repeated_revoke.text
        with factory() as db:
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKeyEvent.id)).where(
                        DeploymentAPIKeyEvent.api_key_id == first_key_id,
                        DeploymentAPIKeyEvent.event_type == "revoked",
                    )
                )
                == 1
            )

        if settings.api_key_rotation_grace_hours == 0:
            replacement_key = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys",
                {"label": "Zero grace replacement"},
            )
            assert replacement_key.status_code == 201, replacement_key.text
            zero_grace_target_id = UUID(replacement_key.json()["id"])
            zero_grace_target_token = replacement_key.json()["key"]
            api_key_ids.append(zero_grace_target_id)
            zero_grace_rotation = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys/{zero_grace_target_id}/rotate",
            )
            assert zero_grace_rotation.status_code == 201, zero_grace_rotation.text
            zero_grace_successor = zero_grace_rotation.json()
            zero_grace_successor_id = UUID(zero_grace_successor["id"])
            api_key_ids.append(zero_grace_successor_id)
            assert zero_grace_successor["key"]
            assert zero_grace_rotation.headers["cache-control"] == "no-store"
            usable_deployment_token = zero_grace_successor["key"]
            with factory() as db:
                assert (
                    authenticate_deployment_api_key(db, zero_grace_target_token, settings) is None
                )
                assert (
                    authenticate_deployment_api_key(db, zero_grace_successor["key"], settings)
                    is not None
                )
        elif remaining_key_ids:
            # Revoking one key freed a slot, so a normal grace rotation can proceed.
            rotation_target_id = remaining_key_ids[0]
            rotation_target_token = remaining_key_tokens[0]
            rotated = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys/{rotation_target_id}/rotate",
            )
            assert rotated.status_code == 201, rotated.text
            assert rotated.headers["cache-control"] == "no-store"
            rotated_body = rotated.json()
            usable_deployment_token = rotated_body["key"]
            rotated_id = UUID(rotated_body["id"])
            api_key_ids.append(rotated_id)
            assert rotated_body["rotated_from_id"] == str(rotation_target_id)
            with factory() as db:
                old_record = db.get(DeploymentAPIKey, rotation_target_id)
                assert old_record is not None
                assert old_record.expires_at is not None
                assert (
                    authenticate_deployment_api_key(db, rotation_target_token, settings)
                    is old_record
                )
                assert (
                    authenticate_deployment_api_key(db, rotated_body["key"], settings) is not None
                )
                assert (
                    db.scalar(
                        select(func.count(DeploymentAPIKeyEvent.id)).where(
                            DeploymentAPIKeyEvent.api_key_id == rotation_target_id,
                            DeploymentAPIKeyEvent.related_api_key_id == rotated_id,
                            DeploymentAPIKeyEvent.event_type == "rotated",
                        )
                    )
                    == 1
                )

        if usable_deployment_token is None:
            # In a one-key configuration with grace enabled, revoking the first key
            # leaves a free slot for a fresh token used by lifecycle checks below.
            fresh_key = _post_with_csrf(
                owner_client,
                f"/deployments/{deployment_id}/api-keys",
                {"label": "Lifecycle test"},
            )
            assert fresh_key.status_code == 201, fresh_key.text
            usable_deployment_token = fresh_key.json()["key"]

        versions_by_source_run = {
            UUID(item["source_training_job_id"]): item for item in history.json()["items"]
        }
        retained_deployment_response = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": versions_by_source_run[run_ids[0]]["id"],
                "name": "Customer Conversion Archive",
            },
        )
        assert retained_deployment_response.status_code == 201, retained_deployment_response.text
        retained_deployment_id = UUID(retained_deployment_response.json()["id"])

        # A deployment must not activate when its registered artifact is missing.
        # Restore the exact bytes even when the assertion fails so later cascade
        # checks operate on a valid disposable artifact set.
        with factory() as db:
            retained_version = db.get(ModelVersion, UUID(versions_by_source_run[run_ids[0]]["id"]))
            assert retained_version is not None
            missing_artifact_path = resolve_storage_path(
                settings, retained_version.artifact_storage_key
            )
        retained_artifact_bytes = missing_artifact_path.read_bytes()
        missing_artifact_path.unlink()
        try:
            missing_artifact_activation = _post_with_csrf(
                owner_client, f"/deployments/{retained_deployment_id}/activate"
            )
            assert missing_artifact_activation.status_code == 409, missing_artifact_activation.text
            assert missing_artifact_activation.json()["error"]["code"] == "artifact_missing"
        finally:
            missing_artifact_path.write_bytes(retained_artifact_bytes)

        # Exercise zero-grace replacement at a one-key limit using the same real services.
        # The in-process app changes only this test instance's approved settings.
        zero_grace_settings = settings.model_copy(
            update={"api_key_rotation_grace_hours": 0, "api_keys_max_per_deployment": 1}
        )
        with TestClient(
            create_app(settings=zero_grace_settings), client=("127.0.0.1", 50000)
        ) as zero_grace_client:
            _login(zero_grace_client, email, password)
            zero_grace_create = _post_with_csrf(
                zero_grace_client,
                f"/deployments/{retained_deployment_id}/api-keys",
                {"label": "Immediate replacement"},
            )
            assert zero_grace_create.status_code == 201, zero_grace_create.text
            zero_grace_old = zero_grace_create.json()
            zero_grace_old_id = UUID(zero_grace_old["id"])
            retained_api_key_ids.append(zero_grace_old_id)
            zero_grace_old_token = zero_grace_old["key"]
            wrong_deployment_key = zero_grace_client.post(
                prediction_path,
                headers={"Authorization": f"Bearer {zero_grace_old_token}"},
                json={"amount": 12.5, "region": "north"},
            )
            assert wrong_deployment_key.status_code == 401, wrong_deployment_key.text
            zero_grace_rotate = _post_with_csrf(
                zero_grace_client,
                f"/deployments/{retained_deployment_id}/api-keys/{zero_grace_old_id}/rotate",
            )
            assert zero_grace_rotate.status_code == 201, zero_grace_rotate.text
            zero_grace_new = zero_grace_rotate.json()
            retained_api_key_ids.append(UUID(zero_grace_new["id"]))
            assert zero_grace_new["rotated_from_id"] == str(zero_grace_old_id)
            with factory() as db:
                old_zero_grace_record = db.get(DeploymentAPIKey, zero_grace_old_id)
                assert old_zero_grace_record is not None
                assert old_zero_grace_record.revoked_at is not None
                assert old_zero_grace_record.expires_at is None
                assert authenticate_deployment_api_key(db, zero_grace_old_token, settings) is None
                assert (
                    authenticate_deployment_api_key(db, zero_grace_new["key"], settings) is not None
                )

        experiment_deployment_response = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": versions_by_source_run[run_ids[1]]["id"],
                "name": "Customer Conversion Experiment",
            },
        )
        assert experiment_deployment_response.status_code == 201, (
            experiment_deployment_response.text
        )
        experiment_deployment_id = UUID(experiment_deployment_response.json()["id"])

        # A same-size artifact mutation must fail the database-bound digest check
        # during activation, before the deployment can become active.
        with factory() as db:
            experiment_version = db.get(
                ModelVersion, UUID(versions_by_source_run[run_ids[1]]["id"])
            )
            assert experiment_version is not None
            tampered_artifact_path = resolve_storage_path(
                settings, experiment_version.artifact_storage_key
            )
        original_artifact_bytes = tampered_artifact_path.read_bytes()
        corrupted_artifact_bytes = bytearray(original_artifact_bytes)
        corrupted_artifact_bytes[0] ^= 1
        tampered_artifact_path.write_bytes(corrupted_artifact_bytes)
        try:
            tampered_artifact_activation = _post_with_csrf(
                owner_client, f"/deployments/{experiment_deployment_id}/activate"
            )
            assert tampered_artifact_activation.status_code == 409, (
                tampered_artifact_activation.text
            )
            assert (
                tampered_artifact_activation.json()["error"]["code"]
                == "artifact_integrity_mismatch"
            )
        finally:
            tampered_artifact_path.write_bytes(original_artifact_bytes)

        # Race two key creations against a one-key deployment allowance. The
        # deployment row lock must serialize the count-and-insert transaction so
        # exactly one caller receives a secret and the other receives the limit.
        limited_key_settings = settings.model_copy(update={"api_keys_max_per_deployment": 1})
        key_creation_barrier = Barrier(2)

        def create_key_concurrently(index: int) -> httpx.Response:
            with TestClient(
                create_app(settings=limited_key_settings),
                client=("127.0.0.1", 50100 + index),
            ) as concurrent_client:
                _login(concurrent_client, email, password)
                key_creation_barrier.wait(timeout=10)
                return _post_with_csrf(
                    concurrent_client,
                    f"/deployments/{experiment_deployment_id}/api-keys",
                    {"label": f"Concurrent contender {index}"},
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            concurrent_key_responses = list(pool.map(create_key_concurrently, range(2)))
        successful_key_responses = [
            response for response in concurrent_key_responses if response.status_code == 201
        ]
        limited_key_responses = [
            response for response in concurrent_key_responses if response.status_code == 409
        ]
        assert len(successful_key_responses) == 1
        assert len(limited_key_responses) == 1
        assert limited_key_responses[0].json()["error"]["code"] == "api_key_limit_reached"
        experiment_api_key_ids.append(UUID(successful_key_responses[0].json()["id"]))
        with factory() as db:
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKey.id)).where(
                        DeploymentAPIKey.deployment_id == experiment_deployment_id,
                        DeploymentAPIKey.revoked_at.is_(None),
                    )
                )
                == 1
            )

        # Concurrent idempotent lifecycle requests must serialize cleanly around
        # the deployment row lock and leave a state consistent with both responses.
        def run_lifecycle_concurrently(index: int, action: str) -> httpx.Response:
            with TestClient(
                create_app(settings=settings),
                client=("127.0.0.1", 50200 + index),
            ) as concurrent_client:
                _login(concurrent_client, email, password)
                lifecycle_barrier.wait(timeout=10)
                return _post_with_csrf(
                    concurrent_client,
                    f"/deployments/{experiment_deployment_id}/{action}",
                )

        lifecycle_barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            concurrent_activations = list(
                pool.map(lambda index: run_lifecycle_concurrently(index, "activate"), range(2))
            )
        assert all(response.status_code == 200 for response in concurrent_activations), [
            response.text for response in concurrent_activations
        ]
        assert all(response.json()["status"] == "active" for response in concurrent_activations)
        assert (
            owner_client.get(f"/deployments/{experiment_deployment_id}").json()["status"]
            == "active"
        )

        lifecycle_barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            concurrent_deactivations = list(
                pool.map(lambda index: run_lifecycle_concurrently(index, "deactivate"), range(2))
            )
        assert all(response.status_code == 200 for response in concurrent_deactivations), [
            response.text for response in concurrent_deactivations
        ]
        assert all(response.json()["status"] == "inactive" for response in concurrent_deactivations)
        assert (
            owner_client.get(f"/deployments/{experiment_deployment_id}").json()["status"]
            == "inactive"
        )

        updated = owner_client.patch(
            f"/models/{model_id}",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Customer Conversion Suite", "description": None},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Customer Conversion Suite"
        assert updated.json()["description"] is None
        assert updated.headers["cache-control"] == "private, no-store"

        deactivated = _post_with_csrf(owner_client, f"/deployments/{deployment_id}/deactivate")
        assert deactivated.status_code == 200, deactivated.text
        assert deactivated.json()["status"] == "inactive"
        assert deactivated.json()["deactivated_at"] is not None
        assert usable_deployment_token is not None
        prediction_after_deactivation = owner_client.post(
            prediction_path,
            headers={"Authorization": f"Bearer {usable_deployment_token}"},
            json={"amount": 12.5, "region": "north"},
        )
        assert prediction_after_deactivation.status_code == 409
        assert prediction_after_deactivation.json()["error"]["code"] == "deployment_inactive"
        reactivated = _post_with_csrf(owner_client, f"/deployments/{deployment_id}/activate")
        assert reactivated.status_code == 200, reactivated.text
        assert reactivated.json()["status"] == "active"

        foreign_list = other_client.get("/models")
        assert foreign_list.status_code == 200, foreign_list.text
        assert foreign_list.json()["items"] == []
        assert other_client.get(f"/models/{model_id}").status_code == 404
        assert other_client.get(f"/models/{model_id}/versions").status_code == 404
        foreign_append = other_client.post(
            f"/models/{model_id}/versions",
            headers={"X-CSRF-Token": other_client.get("/auth/csrf").json()["csrf_token"]},
            json={"source_training_job_id": str(run_ids[2])},
        )
        assert foreign_append.status_code == 404
        foreign_source = other_client.post(
            "/models",
            headers={"X-CSRF-Token": other_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Foreign Source", "source_training_job_id": str(run_ids[0])},
        )
        assert foreign_source.status_code == 404
        assert (
            other_client.get(f"/models/{model_id}/versions/{first_version_id}/bundle").status_code
            == 404
        )

        limits_after = owner_client.get("/system/limits")
        assert limits_after.status_code == 200, limits_after.text
        source_pair_size = sum(
            resolve_storage_path(settings, key).stat().st_size
            + resolve_storage_path(settings, f"{key}.manifest.json").stat().st_size
            for key in generated_storage_keys
        ) // len(generated_storage_keys)
        assert limits_after.json()["storage_used_bytes"] - storage_used_before == (
            source_pair_size * 3
        )

        version_ids = [UUID(item["id"]) for item in history.json()["items"]]
        with factory() as db:
            immutable_version = db.get(ModelVersion, first_version_id)
            assert immutable_version is not None
            immutable_version.algorithm_id = "random_forest_classifier"
            with pytest.raises(DBAPIError):
                db.commit()
            db.rollback()
            persisted_version = db.get(ModelVersion, first_version_id)
            assert persisted_version is not None
            assert persisted_version.algorithm_id == "logistic_regression"
            assert (
                len(list(db.scalars(select(ModelVersion).where(ModelVersion.id.in_(version_ids)))))
                == 3
            )

        # Deleting one model version must leave the logical model and its other versions intact.
        versions_by_run = versions_by_source_run
        version_to_delete = versions_by_run[run_ids[2]]
        version_id_to_delete = UUID(version_to_delete["id"])
        version_impact_response = owner_client.get(
            f"/models/{model_id}/versions/{version_id_to_delete}/deletion-impact"
        )
        assert version_impact_response.status_code == 200, version_impact_response.text
        version_impact = version_impact_response.json()
        assert version_impact["resource_type"] == "model_version"
        assert len(version_impact["model_versions"]) == 1
        assert [item["id"] for item in version_impact["deployments"]] == [str(deployment_id)]
        assert version_impact["models"][0]["versions_remaining"] == 2
        assert not version_impact["models"][0]["will_be_empty"]
        assert (
            other_client.get(
                f"/models/{model_id}/versions/{version_id_to_delete}/deletion-impact"
            ).status_code
            == 404
        )
        stale_version_delete = _delete_with_impact(
            owner_client,
            f"/models/{model_id}/versions/{version_id_to_delete}",
            version_impact["impact_token"] + "x",
        )
        assert stale_version_delete.status_code == 409, stale_version_delete.text
        assert stale_version_delete.json()["error"]["code"] == "deletion_impact_stale"
        fresh_version_impact = stale_version_delete.json()["impact"]
        assert [item["id"] for item in fresh_version_impact["deployments"]] == [str(deployment_id)]
        version_delete = _delete_with_impact(
            owner_client,
            f"/models/{model_id}/versions/{version_id_to_delete}",
            fresh_version_impact["impact_token"],
        )
        assert version_delete.status_code == 202, version_delete.text
        assert version_delete.json()["files_queued"] == 2
        assert version_delete.json()["total_bytes"] == (
            version_to_delete["artifact_size_bytes"] + version_to_delete["manifest_size_bytes"]
        )
        with factory() as db:
            assert db.get(ModelVersion, version_id_to_delete) is None
            assert deployment_id is not None
            assert db.get(Deployment, deployment_id) is None
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKey.id)).where(
                        DeploymentAPIKey.id.in_(api_key_ids)
                    )
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKeyEvent.id)).where(
                        DeploymentAPIKeyEvent.api_key_id.in_(api_key_ids)
                    )
                )
                == 0
            )
            surviving_model = db.get(Model, model_id)
            assert surviving_model is not None
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(ModelVersion.model_id == model_id)
                )
                == 2
            )

        # An active experiment blocks deletion until it reaches a terminal state.
        assert running_run_id is not None
        running_impact = owner_client.get(f"/experiments/{running_run_id}/deletion-impact")
        assert running_impact.status_code == 200, running_impact.text
        assert running_impact.json()["blockers"][0]["code"] == "running_training_job"
        blocked_run_delete = _delete_with_impact(
            owner_client,
            f"/experiments/{running_run_id}",
            running_impact.json()["impact_token"],
        )
        assert blocked_run_delete.status_code == 409, blocked_run_delete.text
        assert blocked_run_delete.json()["error"]["code"] == "experiment_delete_blocked"
        with factory() as db:
            running_job = db.get(TrainingJob, running_run_id)
            assert running_job is not None
            running_job.status = "cancelled"
            running_job.stage = "cancelled"
            running_job.completed_at = datetime.now(UTC)
            db.commit()
        terminal_run_impact = owner_client.get(f"/experiments/{running_run_id}/deletion-impact")
        assert terminal_run_impact.status_code == 200, terminal_run_impact.text
        terminal_run_delete = _delete_with_impact(
            owner_client,
            f"/experiments/{running_run_id}",
            terminal_run_impact.json()["impact_token"],
        )
        assert terminal_run_delete.status_code == 202, terminal_run_delete.text
        assert terminal_run_delete.json()["files_queued"] == 0

        # Deleting an experiment removes its registered version but leaves its model entry.
        run_to_delete = run_ids[1]
        run_impact_response = owner_client.get(f"/experiments/{run_to_delete}/deletion-impact")
        assert run_impact_response.status_code == 200, run_impact_response.text
        run_impact = run_impact_response.json()
        assert len(run_impact["model_versions"]) == 1
        assert [item["id"] for item in run_impact["deployments"]] == [str(experiment_deployment_id)]
        assert run_impact["models"][0]["versions_remaining"] == 1
        assert other_client.get(f"/experiments/{run_to_delete}/deletion-impact").status_code == 404
        run_delete = _delete_with_impact(
            owner_client, f"/experiments/{run_to_delete}", run_impact["impact_token"]
        )
        assert run_delete.status_code == 202, run_delete.text
        with factory() as db:
            assert db.get(TrainingJob, run_to_delete) is None
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(
                        ModelVersion.source_training_job_id == run_to_delete
                    )
                )
                == 0
            )
            assert db.get(Deployment, experiment_deployment_id) is None
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKey.id)).where(
                        DeploymentAPIKey.id.in_(experiment_api_key_ids)
                    )
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKeyEvent.id)).where(
                        DeploymentAPIKeyEvent.api_key_id.in_(experiment_api_key_ids)
                    )
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(ModelVersion.model_id == model_id)
                )
                == 1
            )

        # Deleting a model removes all remaining versions but retains source experiment runs.
        model_impact_response = owner_client.get(f"/models/{model_id}/deletion-impact")
        assert model_impact_response.status_code == 200, model_impact_response.text
        model_impact = model_impact_response.json()
        assert model_impact["models"][0]["will_be_deleted"] is True
        assert len(model_impact["model_versions"]) == 1
        assert [item["id"] for item in model_impact["deployments"]] == [str(retained_deployment_id)]
        assert model_impact["experiments"][0]["will_be_deleted"] is False
        assert other_client.get(f"/models/{model_id}/deletion-impact").status_code == 404
        model_delete = _delete_with_impact(
            owner_client, f"/models/{model_id}", model_impact["impact_token"]
        )
        assert model_delete.status_code == 202, model_delete.text
        with factory() as db:
            assert db.get(Model, model_id) is None
            assert db.get(Deployment, retained_deployment_id) is None
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKey.id)).where(
                        DeploymentAPIKey.id.in_(retained_api_key_ids)
                    )
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count(DeploymentAPIKeyEvent.id)).where(
                        DeploymentAPIKeyEvent.api_key_id.in_(retained_api_key_ids)
                    )
                )
                == 0
            )
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(ModelVersion.model_id == model_id)
                )
                == 0
            )
            assert db.get(TrainingJob, run_ids[0]) is not None

        # Race a registration with deletion of its target model. The owner lock must
        # serialize both operations: either deletion wins and registration sees 404,
        # or registration wins and the deletion preview becomes stale before any row
        # or artifact is removed.
        concurrent_model_response = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Concurrent Delete Model", "source_training_job_id": str(run_ids[2])},
        )
        assert concurrent_model_response.status_code == 201, concurrent_model_response.text
        concurrent_model_id = UUID(concurrent_model_response.json()["model"]["id"])
        initial_version_id = UUID(concurrent_model_response.json()["version"]["id"])
        barrier = Barrier(2)

        def register_during_delete() -> httpx.Response:
            with httpx.Client(base_url=api_url, timeout=45) as client:
                _login(client, email, password)
                csrf_token = client.get("/auth/csrf").json()["csrf_token"]
                barrier.wait(timeout=10)
                return client.post(
                    f"/models/{concurrent_model_id}/versions",
                    headers={"X-CSRF-Token": csrf_token},
                    json={"source_training_job_id": str(run_ids[0])},
                )

        def delete_during_registration() -> httpx.Response:
            with httpx.Client(base_url=api_url, timeout=45) as client:
                _login(client, email, password)
                fresh_preview = client.get(f"/models/{concurrent_model_id}/deletion-impact")
                assert fresh_preview.status_code == 200, fresh_preview.text
                barrier.wait(timeout=10)
                return _delete_with_impact(
                    client,
                    f"/models/{concurrent_model_id}",
                    fresh_preview.json()["impact_token"],
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            append_future = pool.submit(register_during_delete)
            delete_future = pool.submit(delete_during_registration)
            concurrent_append = append_future.result(timeout=60)
            concurrent_delete = delete_future.result(timeout=60)

        assert concurrent_append.status_code in {201, 404}, concurrent_append.text
        if concurrent_delete.status_code == 409:
            assert concurrent_delete.json()["error"]["code"] == "deletion_impact_stale"
            with factory() as db:
                current_versions = list(
                    db.scalars(
                        select(ModelVersion).where(ModelVersion.model_id == concurrent_model_id)
                    )
                )
                concurrent_storage_keys = [
                    key
                    for version in current_versions
                    for key in (
                        version.artifact_storage_key,
                        f"{version.artifact_storage_key}.manifest.json",
                    )
                ]
            refreshed_delete = _delete_with_impact(
                owner_client,
                f"/models/{concurrent_model_id}",
                concurrent_delete.json()["impact"]["impact_token"],
            )
            assert refreshed_delete.status_code == 202, refreshed_delete.text
        else:
            assert concurrent_delete.status_code == 202, concurrent_delete.text
            with factory() as db:
                concurrent_storage_keys = [
                    key
                    for version in [db.get(ModelVersion, initial_version_id)]
                    if version is not None
                    for key in (
                        version.artifact_storage_key,
                        f"{version.artifact_storage_key}.manifest.json",
                    )
                ]
                if not concurrent_storage_keys:
                    concurrent_storage_keys = [
                        entry.storage_key
                        for entry in db.scalars(
                            select(StorageDeletion).where(
                                StorageDeletion.source_type == "model_version"
                            )
                        )
                        if entry.source_id == initial_version_id
                    ]
        with factory() as db:
            assert db.get(Model, concurrent_model_id) is None
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(
                        ModelVersion.model_id == concurrent_model_id
                    )
                )
                == 0
            )
        _wait_for_storage_purge(factory, settings, concurrent_storage_keys)

        # A fresh model tied to a remaining run proves dataset deletion cascades registered
        # copies while leaving the logical registry entry present and empty.
        recreate_response = owner_client.post(
            "/models",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Dataset Cascade Model", "source_training_job_id": str(run_ids[2])},
        )
        assert recreate_response.status_code == 201, recreate_response.text
        dataset_cascade_model_id = UUID(recreate_response.json()["model"]["id"])
        with factory() as db:
            dataset_cascade_version = db.scalar(
                select(ModelVersion).where(ModelVersion.model_id == dataset_cascade_model_id)
            )
            assert dataset_cascade_version is not None
            dataset_cascade_version_id = dataset_cascade_version.id
        dataset_cascade_deployment_response = owner_client.post(
            "/deployments",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={
                "model_version_id": str(dataset_cascade_version_id),
                "name": "Dataset Cascade Deployment",
            },
        )
        assert dataset_cascade_deployment_response.status_code == 201, (
            dataset_cascade_deployment_response.text
        )
        dataset_cascade_deployment_id = UUID(dataset_cascade_deployment_response.json()["id"])
        with factory() as db:
            dataset_version_row = db.get(DatasetVersion, dataset_version_id)
            assert dataset_version_row is not None
            model_version_row = db.scalar(
                select(ModelVersion).where(ModelVersion.model_id == dataset_cascade_model_id)
            )
            assert model_version_row is not None
            dataset_cascade_model_key = model_version_row.artifact_storage_key
            expected_dataset_keys = [dataset_version_row.raw_storage_key]
            if dataset_version_row.parquet_storage_key:
                expected_dataset_keys.append(dataset_version_row.parquet_storage_key)
            remaining_training_jobs = list(
                db.scalars(
                    select(TrainingJob).where(
                        TrainingJob.owner_id == owner_id,
                        TrainingJob.dataset_version_id == dataset_version_id,
                        TrainingJob.artifact_storage_key.is_not(None),
                    )
                )
            )
            for remaining_job in remaining_training_jobs:
                assert remaining_job.artifact_storage_key is not None
                expected_dataset_keys.extend(
                    [
                        remaining_job.artifact_storage_key,
                        f"{remaining_job.artifact_storage_key}.manifest.json",
                    ]
                )
            expected_dataset_keys.extend(
                [dataset_cascade_model_key, f"{dataset_cascade_model_key}.manifest.json"]
            )

        dataset_impact_response = owner_client.get(f"/datasets/{dataset_id}/deletion-impact")
        assert dataset_impact_response.status_code == 200, dataset_impact_response.text
        dataset_impact = dataset_impact_response.json()
        assert any(
            item["id"] == str(dataset_cascade_model_id) and item["will_be_empty"]
            for item in dataset_impact["models"]
        )
        assert any(
            item["model_id"] == str(dataset_cascade_model_id)
            for item in dataset_impact["model_versions"]
        )
        assert [item["id"] for item in dataset_impact["deployments"]] == [
            str(dataset_cascade_deployment_id)
        ]
        assert any(
            item["id"] == str(run_ids[2]) and item["will_be_deleted"]
            for item in dataset_impact["experiments"]
        )
        assert other_client.get(f"/datasets/{dataset_id}/deletion-impact").status_code == 404
        dataset_delete = _delete_with_impact(
            owner_client, f"/datasets/{dataset_id}", dataset_impact["impact_token"]
        )
        assert dataset_delete.status_code == 202, dataset_delete.text
        assert dataset_delete.json()["files_queued"] == len(expected_dataset_keys)
        with factory() as db:
            assert db.get(Dataset, dataset_id) is None
            assert db.get(Deployment, dataset_cascade_deployment_id) is None
            assert db.get(TrainingJob, run_ids[0]) is None
            assert db.get(TrainingJob, run_ids[2]) is None
            assert db.get(TrainingJob, failed_run_id) is None
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(
                        ModelVersion.model_id == dataset_cascade_model_id
                    )
                )
                == 0
            )
            empty_model = db.get(Model, dataset_cascade_model_id)
            assert empty_model is not None
            assert (
                db.scalar(
                    select(func.count(ModelVersion.id)).where(
                        ModelVersion.model_id == dataset_cascade_model_id
                    )
                )
                == 0
            )
        _wait_for_storage_purge(factory, settings, expected_dataset_keys)

    finally:
        if owner_client is not None:
            owner_client.close()
        if other_client is not None:
            other_client.close()
        try:
            with factory() as db:
                model_keys = list(
                    db.scalars(
                        select(ModelVersion.artifact_storage_key).where(
                            ModelVersion.owner_id == owner_id
                        )
                    )
                )
                training_keys = list(
                    db.scalars(
                        select(TrainingJob.artifact_storage_key).where(
                            TrainingJob.owner_id == owner_id,
                            TrainingJob.artifact_storage_key.is_not(None),
                        )
                    )
                )
                dataset_keys = (
                    list(
                        db.scalars(
                            select(DatasetVersion.raw_storage_key)
                            .join(Dataset, Dataset.id == DatasetVersion.dataset_id)
                            .where(Dataset.owner_id == owner_id)
                        )
                    )
                    if dataset_id is not None
                    else []
                )
                parquet_keys = (
                    list(
                        db.scalars(
                            select(DatasetVersion.parquet_storage_key).where(
                                DatasetVersion.dataset_id == dataset_version_id
                            )
                        )
                    )
                    if dataset_version_id is not None
                    else []
                )
                db.execute(delete(Model).where(Model.owner_id == owner_id))
                owner = db.get(User, owner_id)
                if owner is not None:
                    db.delete(owner)
                other_owner = db.get(User, other_owner_id)
                if other_owner is not None:
                    db.delete(other_owner)
                db.commit()
            for key in [*dataset_keys, *parquet_keys]:
                if key:
                    with contextlib.suppress(StorageUnavailable):
                        remove_storage_key(settings, key)
            for key in {*training_keys, *model_keys}:
                if key:
                    with contextlib.suppress(StorageUnavailable):
                        remove_storage_key(settings, key)
                    with contextlib.suppress(StorageUnavailable):
                        remove_storage_key(settings, f"{key}.manifest.json")
            for key in generated_storage_keys:
                with contextlib.suppress(StorageUnavailable):
                    remove_storage_key(settings, key)
                with contextlib.suppress(StorageUnavailable):
                    remove_storage_key(settings, f"{key}.manifest.json")
        finally:
            engine.dispose()

"""Real PostgreSQL/API coverage for registration, concurrency and owner isolation."""

from __future__ import annotations

import contextlib
import io
import json
import os
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pandas as pd
import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.passwords import hash_password
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob
from mccarthy_api.datasets.storage import (
    StorageUnavailable,
    remove_storage_key,
    resolve_storage_path,
)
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
    run_ids: list[UUID] = []
    failed_run_id: UUID | None = None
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

        updated = owner_client.patch(
            f"/models/{model_id}",
            headers={"X-CSRF-Token": owner_client.get("/auth/csrf").json()["csrf_token"]},
            json={"name": "Customer Conversion Suite", "description": None},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["name"] == "Customer Conversion Suite"
        assert updated.json()["description"] is None
        assert updated.headers["cache-control"] == "private, no-store"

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

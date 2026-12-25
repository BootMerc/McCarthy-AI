"""Owner-scoped API boundary tests for experiment preparation previews."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi import HTTPException
from starlette.responses import Response

from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import TrainingJob
from mccarthy_api.datasets.router import (
    ExperimentPreviewRequest,
    TrainingJobSubmissionRequest,
    preview_dataset_experiment,
    resolve_storage_path,
    submit_training_job,
)


class _Database:
    def __init__(self, version: object | None) -> None:
        self.version = version

    def scalar(self, _statement: object) -> object | None:
        return self.version


class _TrainingDatabase:
    def __init__(self, scalar_values: list[object]) -> None:
        self.scalar_values = iter(scalar_values)
        self.job: object | None = None
        self.committed = False
        self.rolled_back = False

    def scalar(self, _statement: object) -> object | None:
        return next(self.scalar_values)

    def execute(self, _statement: object, _parameters: object = None) -> None:
        return None

    def add(self, job: object) -> None:
        self.job = job

    def flush(self) -> None:
        return None

    def refresh(self, job: object) -> None:
        cast(TrainingJob, job).created_at = datetime.now(UTC)

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def _profile_columns() -> list[dict[str, object]]:
    return [
        {
            "name": "amount",
            "type": "float",
            "null_count": 0,
            "distinct_count": 40,
            "distinct_count_lower_bound": 40,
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
            "null_count": 0,
            "distinct_count": 2,
            "distinct_count_lower_bound": 2,
            "examples": [],
        },
    ]


def _payload() -> ExperimentPreviewRequest:
    return ExperimentPreviewRequest.model_validate(
        {
            "task_type": "classification",
            "target_column": "target",
            "features": [
                {"column": "amount", "missing_strategy": "mean"},
                {"column": "region", "missing_strategy": "most_frequent"},
            ],
            "train_percent": 70,
            "validation_percent": 0,
            "test_percent": 30,
            "random_seed": 42,
            "stratify": True,
            "matrix_format": "auto",
        }
    )


def _training_payload() -> TrainingJobSubmissionRequest:
    return TrainingJobSubmissionRequest.model_validate(
        {
            **_payload().model_dump(mode="python"),
            "algorithm_id": "logistic_regression",
            "algorithm_parameters": {"C": 2.0},
        }
    )


def _request(storage_root: Path) -> SimpleNamespace:
    settings = get_settings().model_copy(
        update={"storage_root": storage_root, "storage_min_free_mb": 1}
    )
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)))


def _ready_version(storage_root: Path) -> SimpleNamespace:
    request = _request(storage_root)
    settings = request.app.state.settings
    version_id = uuid4()
    storage_key = f"parquet/test-owner/test-dataset/{version_id}/snapshot.parquet"
    parquet_path = resolve_storage_path(settings, storage_key)
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(
        {
            "amount": [float(index) for index in range(40)],
            "region": ["north" if index % 2 else "south" for index in range(40)],
            "target": ["yes" if index % 2 else "no" for index in range(40)],
        }
    )
    pq.write_table(pa.Table.from_pandas(frame, preserve_index=False), parquet_path)
    version = SimpleNamespace(
        id=version_id,
        status="ready",
        parquet_storage_key=storage_key,
        row_count=len(frame),
        column_count=len(frame.columns),
        profile={"columns": _profile_columns()},
    )
    return SimpleNamespace(version=version, request=request)


def test_experiment_preview_endpoint_reads_owned_ready_parquet_and_returns_preview(
    tmp_path: Path,
) -> None:
    fixture = _ready_version(tmp_path)
    response = preview_dataset_experiment(
        dataset_id=uuid4(),
        version_id=fixture.version.id,
        payload=_payload(),
        request=fixture.request,  # type: ignore[arg-type]
        response=Response(),
        db=_Database(fixture.version),  # type: ignore[arg-type]
        user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
    )

    assert response.matrix_format == "dense"
    assert response.split_rows == {"train": 28, "validation": 0, "test": 12}
    assert response.training_only_fit is True
    assert response.estimator_fitted is False
    assert response.training_preview


def test_experiment_preview_endpoint_hides_versions_not_owned_by_the_user(
    tmp_path: Path,
) -> None:
    fixture = _ready_version(tmp_path)

    with pytest.raises(HTTPException) as caught:
        preview_dataset_experiment(
            dataset_id=uuid4(),
            version_id=fixture.version.id,
            payload=_payload(),
            request=fixture.request,  # type: ignore[arg-type]
            response=Response(),
            db=_Database(None),  # type: ignore[arg-type]
            user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 404


def test_experiment_preview_endpoint_rejects_versions_that_are_not_ready(
    tmp_path: Path,
) -> None:
    fixture = _ready_version(tmp_path)
    fixture.version.status = "processing"

    with pytest.raises(HTTPException) as caught:
        preview_dataset_experiment(
            dataset_id=uuid4(),
            version_id=fixture.version.id,
            payload=_payload(),
            request=fixture.request,  # type: ignore[arg-type]
            response=Response(),
            db=_Database(fixture.version),  # type: ignore[arg-type]
            user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 409
    assert caught.value.detail["code"] == "dataset_not_ready"


def test_experiment_preview_endpoint_rejects_oversized_source_projection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = _ready_version(tmp_path)
    monkeypatch.setattr("mccarthy_api.datasets.router.parse_memory_mb", lambda _value: 0.000001)

    with pytest.raises(HTTPException) as caught:
        preview_dataset_experiment(
            dataset_id=uuid4(),
            version_id=fixture.version.id,
            payload=_payload(),
            request=fixture.request,  # type: ignore[arg-type]
            response=Response(),
            db=_Database(fixture.version),  # type: ignore[arg-type]
            user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 422
    assert caught.value.detail["code"] == "preview_input_memory_exceeded"


def test_training_submission_persists_validated_config_and_memory_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _request(tmp_path)
    settings = request.app.state.settings
    user_id = uuid4()
    version_id = uuid4()
    preview = SimpleNamespace(
        matrix_format="dense",
        memory_estimate={
            "selected_bytes": 16_384,
            "budget_bytes": settings.train_memory_budget_mb * 1024 * 1024,
        },
        split_rows={"train": 28, "validation": 0, "test": 12},
        generated_feature_count=3,
    )
    monkeypatch.setattr(
        "mccarthy_api.datasets.router.preview_dataset_experiment", lambda **_kwargs: preview
    )
    db = _TrainingDatabase([user_id, 0, 0, version_id])
    response = submit_training_job(
        dataset_id=uuid4(),
        version_id=version_id,
        payload=_training_payload(),
        request=request,  # type: ignore[arg-type]
        response=Response(),
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=user_id),  # type: ignore[arg-type]
    )

    assert response.status == "queued"
    assert response.id
    assert response.algorithm_id == "logistic_regression"
    assert response.memory_estimate_bytes == 16_384
    assert response.memory_estimate_bytes <= response.memory_budget_bytes
    assert db.committed is True
    assert db.rolled_back is False
    assert db.job is not None
    assert db.job.algorithm_parameters == {
        "C": 2.0,
        "solver": "lbfgs",
        "max_iter": 1_000,
        "class_weight": None,
    }
    assert "algorithm_id" not in db.job.experiment_config
    assert "algorithm_parameters" not in db.job.experiment_config


@pytest.mark.parametrize(
    ("counts", "expected_code"),
    [
        ([20], "queue_full"),
        ([0, 3], "user_queue_full"),
    ],
)
def test_training_submission_rejects_full_global_or_owner_queue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    counts: list[int],
    expected_code: str,
) -> None:
    request = _request(tmp_path)
    settings = request.app.state.settings
    user_id = uuid4()
    preview = SimpleNamespace(
        matrix_format="dense",
        memory_estimate={
            "selected_bytes": 16_384,
            "budget_bytes": settings.train_memory_budget_mb * 1024 * 1024,
        },
        split_rows={"train": 28, "validation": 0, "test": 12},
        generated_feature_count=3,
    )
    monkeypatch.setattr(
        "mccarthy_api.datasets.router.preview_dataset_experiment", lambda **_kwargs: preview
    )
    db = _TrainingDatabase([user_id, *counts])

    with pytest.raises(HTTPException) as caught:
        submit_training_job(
            dataset_id=uuid4(),
            version_id=uuid4(),
            payload=_training_payload(),
            request=request,  # type: ignore[arg-type]
            response=Response(),
            db=db,  # type: ignore[arg-type]
            user=SimpleNamespace(id=user_id),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 429
    assert caught.value.detail["code"] == expected_code
    assert caught.value.headers == {"Retry-After": "30"}
    assert db.job is None


def test_training_submission_rejects_task_mismatched_algorithm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _request(tmp_path)
    settings = request.app.state.settings
    monkeypatch.setattr(
        "mccarthy_api.datasets.router.preview_dataset_experiment",
        lambda **_kwargs: SimpleNamespace(
            matrix_format="dense",
            memory_estimate={
                "selected_bytes": 16_384,
                "budget_bytes": settings.train_memory_budget_mb * 1024 * 1024,
            },
            split_rows={"train": 28, "validation": 0, "test": 12},
            generated_feature_count=3,
        ),
    )
    payload = _training_payload().model_copy(
        update={"task_type": "regression", "algorithm_id": "logistic_regression"}
    )
    db = _TrainingDatabase([])

    with pytest.raises(HTTPException) as caught:
        submit_training_job(
            dataset_id=uuid4(),
            version_id=uuid4(),
            payload=payload,
            request=request,  # type: ignore[arg-type]
            response=Response(),
            db=db,  # type: ignore[arg-type]
            user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 422
    assert caught.value.detail["code"] == "task_type_mismatch"
    assert db.job is None

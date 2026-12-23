"""Owner-scoped API boundary tests for experiment preparation previews."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi import HTTPException
from starlette.responses import Response

from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.router import (
    ExperimentPreviewRequest,
    preview_dataset_experiment,
    resolve_storage_path,
)


class _Database:
    def __init__(self, version: object | None) -> None:
        self.version = version

    def scalar(self, _statement: object) -> object | None:
        return self.version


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

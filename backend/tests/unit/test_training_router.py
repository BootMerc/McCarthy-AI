"""Owner isolation, cursor paging and safe cancellation for training monitoring."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.responses import Response

from mccarthy_api.training_router import (
    cancel_training_job,
    get_training_job,
    get_training_job_logs,
    list_training_algorithms,
    list_training_jobs,
)


class _Database:
    def __init__(
        self,
        scalar_result: object | None,
        log_rows: list[object] | None = None,
        dataset_info: tuple[object, str] | None = None,
    ) -> None:
        self.scalar_result = scalar_result
        self.log_rows = log_rows or []
        self.dataset_info = dataset_info or (uuid4(), "Retail outcomes")
        self.added: list[object] = []
        self.commits = 0
        self.refreshes = 0

    def scalar(self, _statement: object) -> object | None:
        return self.scalar_result

    def scalars(self, _statement: object) -> list[object]:
        return self.log_rows

    def execute(self, _statement: object) -> object:
        return SimpleNamespace(one_or_none=lambda: self.dataset_info)

    def add(self, value: object) -> None:
        self.added.append(value)

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, _value: object) -> None:
        self.refreshes += 1


def _job(status: str = "running") -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=uuid4(),
        owner_id=uuid4(),
        dataset_version_id=uuid4(),
        status=status,
        stage={
            "running": "fitting",
            "succeeded": "completed",
            "failed": "failed",
            "cancelled": "cancelled",
            "queued": "queued",
        }[status],
        algorithm_id="logistic_regression",
        task_type="classification",
        matrix_format="dense",
        attempt_count=1,
        memory_estimate_bytes=16_384,
        memory_budget_bytes=2_684_354_560,
        train_rows=28,
        generated_feature_count=3,
        cancel_requested=False,
        error_code=None,
        result={"algorithm_id": "logistic_regression", "partitions": {}},
        experiment_config={
            "target_column": "converted",
            "features": [
                {
                    "column": "region",
                    "missing_strategy": "most_frequent",
                    "fill_value": "0",
                    "encoding": "one_hot",
                    "ordinal_categories": [],
                }
            ],
            "remove_duplicates": False,
            "train_percent": 70,
            "validation_percent": 0,
            "test_percent": 30,
            "random_seed": 42,
            "stratify": True,
            "matrix_format": "auto",
        },
        algorithm_parameters={"C": 1.0},
        artifact_storage_key="artifacts/private/model.skops" if status == "succeeded" else None,
        artifact_size_bytes=2048 if status == "succeeded" else None,
        elapsed_seconds=None,
        created_at=now - timedelta(minutes=2),
        started_at=now - timedelta(seconds=30) if status != "queued" else None,
        heartbeat_at=now if status == "running" else None,
        completed_at=now if status in {"succeeded", "failed", "cancelled"} else None,
    )


def test_training_job_detail_is_owner_scoped_and_hides_storage_keys() -> None:
    job = _job("succeeded")
    dataset_id = uuid4()
    db = _Database(job, dataset_info=(dataset_id, "Retail outcomes"))
    response = Response()

    result = get_training_job(
        job_id=job.id,
        response=response,
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=job.owner_id),  # type: ignore[arg-type]
    )

    assert result.status == "succeeded"
    assert result.artifact_available is True
    assert result.artifact_size_bytes == 2048
    assert result.experiment_setup is not None
    assert result.experiment_setup.dataset_id == dataset_id
    assert result.experiment_setup.dataset_name == "Retail outcomes"
    assert result.experiment_setup.dataset_version_id == job.dataset_version_id
    assert result.experiment_setup.target_column == "converted"
    assert result.experiment_setup.features[0].column == "region"
    assert result.experiment_setup.algorithm_parameters == {"C": 1.0}
    assert result.elapsed_seconds == pytest.approx(30, abs=2)
    assert not hasattr(result, "artifact_storage_key")
    assert response.headers["Cache-Control"] == "no-store"


def test_training_job_detail_hides_jobs_owned_by_another_user() -> None:
    job = _job()

    with pytest.raises(HTTPException) as caught:
        get_training_job(
            job_id=job.id,
            response=Response(),
            db=_Database(None),  # type: ignore[arg-type]
            user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        )

    assert caught.value.status_code == 404


def test_training_logs_return_bounded_incremental_cursor_page() -> None:
    job_id = uuid4()
    entries = [
        SimpleNamespace(
            id=7, stage="fitting", message="Fitting model", created_at=datetime.now(UTC)
        ),
        SimpleNamespace(
            id=9,
            stage="evaluating",
            message="Evaluating held-out rows",
            created_at=datetime.now(UTC),
        ),
    ]
    response = get_training_job_logs(
        job_id=job_id,
        response=Response(),
        db=_Database(job_id, entries),  # type: ignore[arg-type]
        user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
        after=6,
        limit=2,
    )

    assert [entry.id for entry in response.items] == [7, 9]
    assert response.next_cursor == 9


def test_queued_training_job_is_cancelled_immediately() -> None:
    job = _job("queued")
    db = _Database(job)

    result = cancel_training_job(
        job_id=job.id,
        response=Response(),
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=job.owner_id),  # type: ignore[arg-type]
    )

    assert result.status == "cancelled"
    assert result.stage == "cancelled"
    assert job.completed_at is not None
    assert len(db.added) == 1
    assert db.commits == 1


def test_running_training_job_records_a_safe_boundary_cancellation_request() -> None:
    job = _job("running")
    current_stage = job.stage
    db = _Database(job)

    result = cancel_training_job(
        job_id=job.id,
        response=Response(),
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=job.owner_id),  # type: ignore[arg-type]
    )

    assert result.status == "running"
    assert result.cancel_requested is True
    assert job.stage == current_stage
    assert len(db.added) == 1
    assert db.commits == 1


def test_running_cancellation_is_idempotent() -> None:
    job = _job("running")
    job.cancel_requested = True
    db = _Database(job)

    result = cancel_training_job(
        job_id=job.id,
        response=Response(),
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=job.owner_id),  # type: ignore[arg-type]
    )

    assert result.cancel_requested is True
    assert db.added == []


def test_training_algorithm_catalog_exposes_catalog_owned_options() -> None:
    response = Response()

    catalog = list_training_algorithms(
        response=response,
        _user=SimpleNamespace(id=uuid4()),  # type: ignore[arg-type]
    )

    assert len(catalog.items) == 14
    logistic = next(item for item in catalog.items if item.id == "logistic_regression")
    assert logistic.display_name == "Logistic Regression"
    assert logistic.task_type == "classification"
    assert {parameter.name for parameter in logistic.parameters} == {
        "C",
        "solver",
        "max_iter",
        "class_weight",
    }
    assert response.headers["Cache-Control"] == "private, no-store"


def test_training_job_list_is_owner_scoped_and_returns_paged_receipts() -> None:
    owner_id = uuid4()
    now = datetime.now(UTC)
    jobs = [
        SimpleNamespace(
            id=uuid4(),
            owner_id=owner_id,
            status="succeeded",
            task_type="classification",
            algorithm_id="logistic_regression",
            matrix_format="dense",
            artifact_storage_key="private/model.skops",
            artifact_size_bytes=2048,
            created_at=now,
            started_at=now - timedelta(seconds=10),
            completed_at=now,
        )
    ]

    class _ListDatabase(_Database):
        def __init__(self) -> None:
            super().__init__(None)
            self.statements: list[object] = []

        def scalar(self, _statement: object) -> int:
            self.statements.append(_statement)
            return 3

        def scalars(self, _statement: object) -> list[object]:
            self.statements.append(_statement)
            return jobs

    response = Response()
    db = _ListDatabase()
    result = list_training_jobs(
        response=response,
        db=db,  # type: ignore[arg-type]
        user=SimpleNamespace(id=owner_id),  # type: ignore[arg-type]
        limit=1,
        offset=1,
    )

    assert result.total == 3
    assert result.limit == 1
    assert result.offset == 1
    assert len(result.items) == 1
    assert result.items[0].id == jobs[0].id
    assert result.items[0].artifact_available is True
    assert not hasattr(result.items[0], "artifact_storage_key")
    assert response.headers["Cache-Control"] == "private, no-store"
    assert len(db.statements) == 2
    assert all("training_jobs.owner_id" in str(statement) for statement in db.statements)

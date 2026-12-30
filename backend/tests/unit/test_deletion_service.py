"""Storage impact and transactional purge-journal helpers for confirmed cascades."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from mccarthy_api.datasets.models import StorageDeletion
from mccarthy_api.deletion.service import (
    StorageFile,
    canonical_storage_files,
    dataset_file_specs,
    deployment_deletion_impacts,
    journal_storage_files,
    model_version_file_specs,
    storage_impact,
)
from mccarthy_api.deployments.models import Deployment
from mccarthy_api.registry.models import Model, ModelVersion


def test_dataset_file_specs_include_dataset_training_and_registered_version_files() -> None:
    dataset_version = SimpleNamespace(
        id=uuid4(),
        raw_storage_key="raw/u/d/v.csv",
        raw_size_bytes=100,
        parquet_storage_key="parquet/u/d/v.parquet",
        parquet_size_bytes=200,
    )
    training_job = SimpleNamespace(
        id=uuid4(), artifact_storage_key="artifacts/u/run/model.skops", artifact_size_bytes=310
    )
    model_version = SimpleNamespace(
        id=uuid4(),
        artifact_storage_key="models/u/m/v/model.skops",
        artifact_size_bytes=400,
        manifest_size_bytes=50,
    )

    files = dataset_file_specs([dataset_version], [training_job], [model_version])
    impact, file_count, total_bytes = storage_impact(files)

    assert file_count == 6
    assert total_bytes == 100 + 200 + 310 + 400 + 50
    assert {item["kind"] for item in impact} == {
        "raw_upload",
        "parquet_snapshot",
        "model_artifact",
    }
    model_files = [item for item in files if item.source_type == "model_version"]
    assert {item.storage_key for item in model_files} == {
        "models/u/m/v/model.skops",
        "models/u/m/v/model.skops.manifest.json",
    }
    assert sum(item.size_bytes for item in model_files) == 450


def test_storage_impact_deduplicates_exact_keys_and_rejects_conflicting_owners() -> None:
    source_id = uuid4()
    duplicate = StorageFile(
        "models/u/m/v/model.skops", "model_artifact", "model_version", source_id, 100
    )
    files = [duplicate, duplicate]

    impact, file_count, total_bytes = storage_impact(files)

    assert file_count == 1
    assert total_bytes == 100
    assert next(item for item in impact if item["kind"] == "model_artifact")["file_count"] == 1
    with pytest.raises(ValueError, match="multiple deletion resources"):
        canonical_storage_files(
            [
                duplicate,
                StorageFile(duplicate.storage_key, "model_artifact", "model_version", uuid4(), 100),
            ]
        )


def test_journal_storage_files_deduplicates_and_requeues_completed_entries() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    event.listen(
        engine,
        "connect",
        lambda connection, _record: (
            connection.create_function("btrim", 1, lambda value: value.strip()),
            connection.create_function("char_length", 1, len),
        ),
    )
    StorageDeletion.__table__.create(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    source_id = uuid4()
    files = [
        StorageFile("models/u/m/v/model.skops", "model_artifact", "model_version", source_id, 100),
        StorageFile(
            "models/u/m/v/model.skops.manifest.json",
            "model_artifact",
            "model_version",
            source_id,
            50,
        ),
    ]
    with factory() as db:
        db.add(
            StorageDeletion(
                storage_key=files[0].storage_key,
                file_kind="model_artifact",
                source_type="model_version",
                source_id=source_id,
                status="done",
                completed_at=datetime.now(UTC),
            )
        )
        db.commit()

    with factory() as db:
        count = journal_storage_files(db, [*files, files[0]])
        db.commit()
        entries = list(db.scalars(select(StorageDeletion).order_by(StorageDeletion.storage_key)))

    assert count == 2
    assert len(entries) == 2
    assert all(item.status == "pending" for item in entries)
    assert all(item.completed_at is None for item in entries)
    assert all(item.next_attempt_at is not None for item in entries)
    engine.dispose()


def test_model_version_file_specs_include_artifact_and_manifest_sizes() -> None:
    version = SimpleNamespace(
        id=uuid4(),
        artifact_storage_key="models/u/m/v/model.skops",
        artifact_size_bytes=512,
        manifest_size_bytes=128,
    )

    files = model_version_file_specs(version)

    assert len(files) == 2
    assert sum(item.size_bytes for item in files) == 640
    assert {item.source_type for item in files} == {"model_version"}


def test_deployment_deletion_impacts_return_safe_metadata_for_selected_versions() -> None:
    owner_id = uuid4()
    model_id = uuid4()
    version_id = uuid4()
    deployment_id = uuid4()
    version = cast(ModelVersion, SimpleNamespace(id=version_id))
    deployment = cast(
        Deployment,
        SimpleNamespace(
            id=deployment_id,
            name="Production",
            status="active",
            model_version_id=version_id,
            owner_id=owner_id,
        ),
    )
    model_version = cast(
        ModelVersion,
        SimpleNamespace(
            id=version_id,
            owner_id=owner_id,
            model_id=model_id,
            version_number=4,
            artifact_storage_key="private/model.skops",
        ),
    )
    model = cast(Model, SimpleNamespace(id=model_id, owner_id=owner_id, name="Conversion model"))

    class _Rows:
        def all(self) -> list[tuple[Deployment, ModelVersion, Model]]:
            return [(deployment, model_version, model)]

    class _Database:
        def execute(self, _statement: object) -> _Rows:
            return _Rows()

    impacts = deployment_deletion_impacts(
        cast(Session, _Database()),
        owner_id=owner_id,
        model_versions=[version],
    )

    assert impacts == [
        {
            "id": deployment_id,
            "name": "Production",
            "status": "active",
            "model_version_id": version_id,
            "model_name": "Conversion model",
            "version_number": 4,
            "will_be_deleted": True,
        }
    ]
    assert "artifact_storage_key" not in str(impacts)


def test_deployment_deletion_impacts_skip_database_lookup_without_versions() -> None:
    class _Database:
        def execute(self, _statement: object) -> None:
            raise AssertionError("No query should be issued for an empty version set.")

    assert (
        deployment_deletion_impacts(
            cast(Session, _Database()),
            owner_id=uuid4(),
            model_versions=[],
        )
        == []
    )

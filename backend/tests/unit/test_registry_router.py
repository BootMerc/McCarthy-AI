"""Registry response allowlists and safe artifact-error mapping."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException

from mccarthy_api.registry.router import (
    _registration_error,
    _TemporaryBundleFileResponse,
    _version_response,
)
from mccarthy_ml.artifacts import ModelArtifactError


def test_version_response_excludes_private_storage_keys_and_paths() -> None:
    version = SimpleNamespace(
        id=uuid4(),
        model_id=uuid4(),
        version_number=1,
        source_training_job_id=uuid4(),
        dataset_id=uuid4(),
        dataset_version_id=uuid4(),
        dataset_name="Retail customers",
        dataset_version_number=2,
        task_type="classification",
        algorithm_id="logistic_regression",
        matrix_format="dense",
        algorithm_parameters={"C": 1.0},
        experiment_config={"target_column": "converted"},
        evaluation_snapshot={"partitions": {"test": {"metrics": {"accuracy": 0.9}}}},
        artifact_storage_key="models/private/path/model.skops",
        artifact_size_bytes=1234,
        artifact_sha256="a" * 64,
        manifest_size_bytes=256,
        manifest_metadata={"format": "skops"},
        created_at=datetime.now(UTC),
    )

    response = _version_response(version).model_dump(mode="json")

    assert response["artifact_sha256"] == "a" * 64
    assert "artifact_storage_key" not in response
    assert all("private/path" not in str(value) for value in response.values())


def test_invalid_artifact_errors_are_translated_without_leaking_loader_details() -> None:
    error = ModelArtifactError("artifact_integrity_mismatch", "internal digest path detail")

    response = _registration_error(error)

    assert isinstance(response, HTTPException)
    assert response.status_code == 409
    assert response.detail["code"] == "training_artifact_invalid"
    assert "internal digest path detail" not in str(response.detail)


def test_temporary_bundle_response_removes_archive_after_streaming(tmp_path) -> None:
    archive = tmp_path / "model-bundle.zip"
    archive.write_bytes(b"verified archive")
    response = _TemporaryBundleFileResponse(archive, filename="model-v1.zip")
    sent_messages: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent_messages.append(message)

    asyncio.run(
        response(
            {
                "type": "http",
                "method": "GET",
                "headers": [],
                "asgi": {"version": "3.0", "spec_version": "2.4"},
            },
            receive,
            send,
        )
    )

    assert any(
        message.get("type") == "http.response.body" and message.get("body") == b"verified archive"
        for message in sent_messages
    )
    assert not archive.exists()


def test_temporary_bundle_response_removes_archive_when_streaming_fails(tmp_path) -> None:
    archive = tmp_path / "model-bundle.zip"
    archive.write_bytes(b"verified archive")
    response = _TemporaryBundleFileResponse(archive, filename="model-v1.zip")

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        if message.get("type") == "http.response.body":
            raise OSError("simulated client disconnect")

    try:
        asyncio.run(
            response(
                {
                    "type": "http",
                    "method": "GET",
                    "headers": [],
                    "asgi": {"version": "3.0", "spec_version": "2.4"},
                },
                receive,
                send,
            )
        )
    except OSError as error:
        assert str(error) == "simulated client disconnect"
    else:
        raise AssertionError("The simulated streaming failure should reach the caller.")

    assert not archive.exists()

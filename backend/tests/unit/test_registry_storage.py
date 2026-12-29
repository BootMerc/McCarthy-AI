"""Private staging, digest verification and cleanup for model-version artifact copies."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import resolve_storage_path
from mccarthy_api.registry import storage as registry_storage
from mccarthy_ml.artifacts import ModelArtifactError


def make_settings(root: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=root,
        storage_min_free_mb=1,
    )


def _source_pair(settings: Settings) -> tuple[str, bytes, bytes]:
    storage_key = "artifacts/owner/run/model.skops"
    artifact_bytes = b"verified-skops-test-payload"
    manifest = {
        "schema_version": 1,
        "format": "skops",
        "algorithm_id": "logistic_regression",
        "task_type": "classification",
        "matrix_format": "dense",
        "feature_names": ["amount", "region"],
        "artifact_size": len(artifact_bytes),
        "sha256": hashlib.sha256(artifact_bytes).hexdigest(),
        "library_versions": {"scikit-learn": "test"},
        "trusted_types": [],
        "pipeline_steps": ["preprocessor", "estimator"],
    }
    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode()
    for key, content in (
        (storage_key, artifact_bytes),
        (f"{storage_key}.manifest.json", manifest_bytes),
    ):
        path = resolve_storage_path(settings, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return storage_key, artifact_bytes, manifest_bytes


def test_version_artifact_is_copied_verified_and_published_independently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path / "private")
    source_key, artifact_bytes, manifest_bytes = _source_pair(settings)
    verified: list[tuple[Path, str | None]] = []

    def verify(path: Path, *, expected_algorithm_id: str | None = None) -> object:
        verified.append((path, expected_algorithm_id))
        assert path.read_bytes() == artifact_bytes
        return object()

    monkeypatch.setattr(registry_storage, "load_model_artifact", verify)
    destination_key = "models/owner/model/version-1/model.skops"

    published = registry_storage.publish_model_version_artifact(
        settings,
        source_storage_key=source_key,
        destination_storage_key=destination_key,
        expected_total_size_bytes=len(artifact_bytes) + len(manifest_bytes),
        expected_algorithm_id="logistic_regression",
        expected_task_type="classification",
        expected_matrix_format="dense",
    )

    destination = resolve_storage_path(settings, destination_key)
    destination_manifest = resolve_storage_path(settings, f"{destination_key}.manifest.json")
    assert len(verified) == 1
    assert verified[0][1] == "logistic_regression"
    assert destination.read_bytes() == artifact_bytes
    assert destination_manifest.read_bytes() == manifest_bytes
    assert resolve_storage_path(settings, source_key).read_bytes() == artifact_bytes
    assert published.artifact_size_bytes == len(artifact_bytes)
    assert published.manifest_size_bytes == len(manifest_bytes)
    assert published.artifact_sha256 == hashlib.sha256(artifact_bytes).hexdigest()
    assert published.storage_key == destination_key
    assert published.manifest_metadata["format"] == "skops"
    assert not list((settings.storage_root / ".staging").glob("*"))


def test_tampered_copied_artifact_is_rejected_and_no_final_files_remain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path / "private")
    source_key, artifact_bytes, manifest_bytes = _source_pair(settings)

    def reject(_path: Path, *, expected_algorithm_id: str | None = None) -> object:
        raise ModelArtifactError("artifact_integrity_mismatch", "tampered")

    monkeypatch.setattr(registry_storage, "load_model_artifact", reject)
    destination_key = "models/owner/model/version-1/model.skops"

    with pytest.raises(ModelArtifactError) as caught:
        registry_storage.publish_model_version_artifact(
            settings,
            source_storage_key=source_key,
            destination_storage_key=destination_key,
            expected_total_size_bytes=len(artifact_bytes) + len(manifest_bytes),
            expected_algorithm_id="logistic_regression",
            expected_task_type="classification",
            expected_matrix_format="dense",
        )

    assert caught.value.code == "artifact_integrity_mismatch"
    assert not resolve_storage_path(settings, destination_key).exists()
    assert not resolve_storage_path(settings, f"{destination_key}.manifest.json").exists()
    assert not list((settings.storage_root / ".staging").glob("*"))


def test_manifest_digest_mismatch_is_rejected_even_after_loader_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path / "private")
    source_key, artifact_bytes, manifest_bytes = _source_pair(settings)
    source_manifest = resolve_storage_path(settings, f"{source_key}.manifest.json")
    manifest = json.loads(source_manifest.read_text(encoding="utf-8"))
    manifest["sha256"] = "0" * 64
    source_manifest.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(registry_storage, "load_model_artifact", lambda *_args, **_kwargs: object())
    expected_total = len(artifact_bytes) + len(source_manifest.read_bytes())
    destination_key = "models/owner/model/version-1/model.skops"

    with pytest.raises(ModelArtifactError) as caught:
        registry_storage.publish_model_version_artifact(
            settings,
            source_storage_key=source_key,
            destination_storage_key=destination_key,
            expected_total_size_bytes=expected_total,
            expected_algorithm_id="logistic_regression",
            expected_task_type="classification",
            expected_matrix_format="dense",
        )

    assert caught.value.code == "artifact_metadata_mismatch"
    assert not resolve_storage_path(settings, destination_key).exists()
    assert not list((settings.storage_root / ".staging").glob("*"))

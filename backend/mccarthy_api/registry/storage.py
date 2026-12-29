"""Verified, independent publication of model-version artifacts."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import (
    StorageSpaceLow,
    StorageUnavailable,
    ensure_storage_reserve,
    resolve_storage_path,
)
from mccarthy_ml.artifacts import ModelArtifactError, load_model_artifact


@dataclass(frozen=True, slots=True)
class PublishedModelArtifact:
    """Safe metadata for one independently published model-version artifact pair."""

    storage_key: str
    artifact_size_bytes: int
    artifact_sha256: str
    manifest_size_bytes: int
    manifest_metadata: dict[str, object]


def _copy_file(source: Path, destination: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size_bytes = 0
    try:
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(destination.parent, 0o700)
        with source.open("rb") as reader, destination.open("xb") as writer:
            os.chmod(destination, 0o600)
            while chunk := reader.read(1024 * 1024):
                writer.write(chunk)
                digest.update(chunk)
                size_bytes += len(chunk)
            writer.flush()
            os.fsync(writer.fileno())
        return size_bytes, digest.hexdigest()
    except OSError as exc:
        raise StorageUnavailable("The model artifact could not be staged safely.") from exc


def _remove_paths(paths: tuple[Path, ...]) -> None:
    failures: list[OSError] = []
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            failures.append(exc)
    if failures:
        raise StorageUnavailable(
            "Unpublished model artifact files could not be removed."
        ) from failures[0]


def publish_model_version_artifact(
    settings: Settings,
    *,
    source_storage_key: str,
    destination_storage_key: str,
    expected_total_size_bytes: int,
    expected_algorithm_id: str,
    expected_task_type: str,
    expected_matrix_format: str,
) -> PublishedModelArtifact:
    """Copy, verify and atomically publish a new artifact/manifest pair.

    The source training artifact is never modified. Both source files are copied to private
    staging, and the staged copy must pass the existing skops loader before either final key
    becomes visible. A partial publication is removed before this function returns an error.
    """
    source_artifact = resolve_storage_path(settings, source_storage_key)
    source_manifest = resolve_storage_path(settings, f"{source_storage_key}.manifest.json")
    if not source_artifact.is_file() or not source_manifest.is_file():
        raise ModelArtifactError(
            "artifact_missing", "The training artifact or manifest is missing."
        )

    try:
        source_artifact_size = source_artifact.stat().st_size
        source_manifest_size = source_manifest.stat().st_size
    except OSError as exc:
        raise StorageUnavailable("The source model artifact could not be inspected.") from exc
    total_size = source_artifact_size + source_manifest_size
    if total_size <= 0 or total_size != expected_total_size_bytes:
        raise ModelArtifactError(
            "artifact_integrity_mismatch",
            "The training artifact size no longer matches its saved metadata.",
        )
    ensure_storage_reserve(settings, total_size)

    staging_id = uuid4().hex
    staging_artifact_key = f".staging/{staging_id}.skops"
    staging_manifest_key = f"{staging_artifact_key}.manifest.json"
    staging_artifact = resolve_storage_path(settings, staging_artifact_key)
    staging_manifest = resolve_storage_path(settings, staging_manifest_key)
    final_artifact = resolve_storage_path(settings, destination_storage_key)
    final_manifest = resolve_storage_path(settings, f"{destination_storage_key}.manifest.json")
    if final_artifact.exists() or final_manifest.exists():
        raise StorageUnavailable("The generated model-version storage key already exists.")

    try:
        copied_artifact_size, copied_artifact_sha256 = _copy_file(source_artifact, staging_artifact)
        copied_manifest_size, _ = _copy_file(source_manifest, staging_manifest)
        if (copied_artifact_size, copied_manifest_size) != (
            source_artifact_size,
            source_manifest_size,
        ):
            raise ModelArtifactError(
                "artifact_integrity_mismatch", "The staged model artifact changed while copying."
            )

        load_model_artifact(staging_artifact, expected_algorithm_id=expected_algorithm_id)
        try:
            manifest = json.loads(staging_manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ModelArtifactError(
                "artifact_manifest_invalid", "The copied model manifest is missing or invalid."
            ) from exc
        if (
            manifest.get("task_type") != expected_task_type
            or manifest.get("matrix_format") != expected_matrix_format
            or manifest.get("artifact_size") != copied_artifact_size
            or manifest.get("sha256") != copied_artifact_sha256
        ):
            raise ModelArtifactError(
                "artifact_metadata_mismatch",
                "The verified artifact does not match the saved training-run metadata.",
            )

        manifest_metadata: dict[str, object] = {
            "schema_version": manifest["schema_version"],
            "format": manifest["format"],
            "algorithm_id": manifest["algorithm_id"],
            "task_type": manifest["task_type"],
            "matrix_format": manifest["matrix_format"],
            "feature_names": manifest["feature_names"],
            "library_versions": manifest["library_versions"],
            "trusted_types": manifest["trusted_types"],
            "pipeline_steps": manifest["pipeline_steps"],
        }

        final_artifact.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(final_artifact.parent, 0o700)
        os.replace(staging_artifact, final_artifact)
        os.chmod(final_artifact, 0o600)
        os.replace(staging_manifest, final_manifest)
        os.chmod(final_manifest, 0o600)
        return PublishedModelArtifact(
            storage_key=destination_storage_key,
            artifact_size_bytes=copied_artifact_size,
            artifact_sha256=copied_artifact_sha256,
            manifest_size_bytes=copied_manifest_size,
            manifest_metadata=manifest_metadata,
        )
    except (ModelArtifactError, StorageSpaceLow, StorageUnavailable):
        _remove_paths((staging_artifact, staging_manifest, final_artifact, final_manifest))
        raise
    except OSError as exc:
        _remove_paths((staging_artifact, staging_manifest, final_artifact, final_manifest))
        raise StorageUnavailable("The model artifact could not be published.") from exc

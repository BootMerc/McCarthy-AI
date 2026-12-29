"""Verified model ZIP contents, dependency pins and safe example prediction."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import resolve_storage_path
from mccarthy_api.registry.bundles import ModelBundleError, create_model_bundle
from mccarthy_ml.artifacts import save_model_artifact
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    FeaturePreparation,
    SplitPreparation,
)
from mccarthy_ml.training import run_training_evaluation


def _model_version(tmp_path: Path) -> tuple[Settings, SimpleNamespace, pd.DataFrame]:
    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        storage_root=tmp_path / "private",
        storage_min_free_mb=1,
        user_storage_quota_mb=32,
    )
    frame = pd.DataFrame(
        {
            "amount": range(40),
            "region": ["north" if index % 2 else "south" for index in range(40)],
            "target": ["yes" if index % 2 else "no" for index in range(40)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="classification",
        target_column="target",
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        ),
        split=SplitPreparation(random_seed=17, stratify=True),
        matrix_format="dense",
    )
    trained = run_training_evaluation(frame, config, "logistic_regression", {"C": 1.0}, n_jobs=1)
    sample = frame.loc[:0, ["amount", "region"]]
    storage_key = "models/owner/model/version-1/model.skops"
    artifact_path = resolve_storage_path(settings, storage_key)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    manifest = save_model_artifact(
        trained.fitted_pipeline,
        artifact_path,
        algorithm_id=trained.algorithm_id,
        task_type=trained.task_type,
        matrix_format=trained.matrix_format,
        feature_names=trained.feature_names,
        verification_features=sample,
    )
    manifest_path = artifact_path.with_name(artifact_path.name + ".manifest.json")
    raw_manifest = manifest.as_dict()
    manifest_metadata = {
        key: raw_manifest[key]
        for key in (
            "schema_version",
            "format",
            "algorithm_id",
            "task_type",
            "matrix_format",
            "feature_names",
            "library_versions",
            "trusted_types",
            "pipeline_steps",
        )
    }
    version = SimpleNamespace(
        version_number=1,
        algorithm_id=trained.algorithm_id,
        task_type=trained.task_type,
        matrix_format=trained.matrix_format,
        artifact_storage_key=storage_key,
        artifact_size_bytes=artifact_path.stat().st_size,
        artifact_sha256=hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        manifest_size_bytes=manifest_path.stat().st_size,
        manifest_metadata=manifest_metadata,
    )
    return settings, version, sample


def test_model_bundle_has_exact_members_verified_pins_and_working_prediction(
    tmp_path: Path,
) -> None:
    settings, version, sample = _model_version(tmp_path)

    bundle = create_model_bundle(settings, "Customer Conversion / Model", version)

    assert bundle.filename == "customer-conversion-model-v1.zip"
    with zipfile.ZipFile(bundle.path) as archive:
        assert archive.namelist() == [
            "model.skops",
            "manifest.json",
            "requirements.txt",
            "predict.py",
        ]
        extracted = tmp_path / "extracted"
        archive.extractall(extracted)
        manifest = json.loads((extracted / "manifest.json").read_text(encoding="utf-8"))
        requirements = (extracted / "requirements.txt").read_text(encoding="utf-8")
        assert (
            hashlib.sha256((extracted / "model.skops").read_bytes()).hexdigest()
            == manifest["sha256"]
        )
        assert f"numpy=={manifest['library_versions']['numpy']}" in requirements
        assert f"scikit-learn=={manifest['library_versions']['scikit-learn']}" in requirements
        assert "pandas==" in requirements
        assert "xgboost==" not in requirements

    input_values = {
        "amount": int(sample.iloc[0]["amount"]),
        "region": str(sample.iloc[0]["region"]),
    }
    uv_executable = shutil.which("uv")
    assert uv_executable is not None, "The project test environment requires uv."
    bundle_environment = tmp_path / "bundle-venv"
    created_environment = subprocess.run(
        [uv_executable, "venv", "--python", sys.executable, str(bundle_environment)],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert created_environment.returncode == 0, created_environment.stderr
    bundle_python = (
        bundle_environment / "Scripts" / "python.exe"
        if os.name == "nt"
        else bundle_environment / "bin" / "python"
    )
    installed_dependencies = subprocess.run(
        [
            uv_executable,
            "pip",
            "install",
            "--python",
            str(bundle_python),
            "--requirements",
            str(extracted / "requirements.txt"),
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
        timeout=180,
    )
    assert installed_dependencies.returncode == 0, installed_dependencies.stderr
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    completed = subprocess.run(
        [str(bundle_python), str(extracted / "predict.py"), json.dumps(input_values)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert len(json.loads(completed.stdout)) == 1
    assert bundle.path.exists()


def test_tampered_registered_artifact_is_rejected_before_bundle_creation(
    tmp_path: Path,
) -> None:
    settings, version, _ = _model_version(tmp_path)
    artifact_path = resolve_storage_path(settings, version.artifact_storage_key)
    content = bytearray(artifact_path.read_bytes())
    content[0] ^= 1
    artifact_path.write_bytes(content)

    with pytest.raises(ModelBundleError) as caught:
        create_model_bundle(settings, "Tampered Model", version)

    assert caught.value.code == "model_bundle_invalid"
    assert not (settings.storage_root / ".downloads").exists()


def test_registered_manifest_metadata_mismatch_is_rejected(tmp_path: Path) -> None:
    settings, version, _ = _model_version(tmp_path)
    manifest_path = resolve_storage_path(settings, f"{version.artifact_storage_key}.manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["algorithm_id"] = "decision_tree_classifier"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    version.manifest_size_bytes = manifest_path.stat().st_size

    with pytest.raises(ModelBundleError) as caught:
        create_model_bundle(settings, "Invalid Manifest", version)

    assert caught.value.code == "model_bundle_invalid"
    assert not (settings.storage_root / ".downloads").exists()

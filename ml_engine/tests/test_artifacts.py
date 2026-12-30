"""Security and compatibility tests for skops-only model persistence."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from mccarthy_ml.algorithms import get_algorithm_catalog
from mccarthy_ml.artifacts import (
    TRUSTED_TYPES,
    ModelArtifactError,
    load_model_artifact,
    save_model_artifact,
)
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    ExperimentPreviewError,
    FeaturePreparation,
    SplitPreparation,
)
from mccarthy_ml.training import run_training_evaluation


def _classification_frame(rows: int = 80) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": range(rows),
            "region": ["north" if index % 3 else "south" for index in range(rows)],
            "label": ["yes" if index % 4 in {0, 1} else "no" for index in range(rows)],
        }
    )


def _classification_config(matrix_format: str = "auto") -> ExperimentPreviewConfig:
    return ExperimentPreviewConfig(
        task_type="classification",
        target_column="label",
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        ),
        split=SplitPreparation(
            train_percent=60,
            validation_percent=20,
            test_percent=20,
            random_seed=17,
            stratify=True,
        ),
        matrix_format=matrix_format,  # type: ignore[arg-type]
    )


def _trained_result(matrix_format: str = "dense"):
    frame = _classification_frame()
    config = _classification_config(matrix_format=matrix_format)
    result = run_training_evaluation(frame, config, "logistic_regression")
    sample = frame.loc[:7, ["amount", "region"]]
    return result, sample


def _save(tmp_path, matrix_format: str = "dense"):
    result, sample = _trained_result(matrix_format)
    path = tmp_path / "model.skops"
    manifest = save_model_artifact(
        result.fitted_pipeline,
        path,
        algorithm_id=result.algorithm_id,
        task_type=result.task_type,
        matrix_format=result.matrix_format,
        feature_names=result.feature_names,
        verification_features=sample,
    )
    return path, manifest, result, sample


def test_dense_artifact_round_trip_and_manifest(tmp_path) -> None:
    path, manifest, result, sample = _save(tmp_path)

    restored = load_model_artifact(path, expected_algorithm_id="logistic_regression")

    assert manifest.format == "skops"
    assert manifest.sha256 and manifest.artifact_size == path.stat().st_size
    assert manifest.library_versions["scikit-learn"]
    assert set(manifest.trusted_types) <= TRUSTED_TYPES
    assert (restored.predict(sample) == result.fitted_pipeline.predict(sample)).all()
    assert (tmp_path / "model.skops.manifest.json").is_file()


def test_sparse_artifact_round_trip(tmp_path) -> None:
    path, manifest, result, sample = _save(tmp_path, "sparse")

    restored = load_model_artifact(path)

    assert manifest.matrix_format == "sparse"
    assert (restored.predict(sample) == result.fitted_pipeline.predict(sample)).all()


def test_artifact_tampering_is_rejected_before_load(tmp_path) -> None:
    path, _, _, _ = _save(tmp_path)
    path.write_bytes(path.read_bytes() + b"tampered")

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path)

    assert caught.value.code == "artifact_integrity_mismatch"


def test_wrong_expected_algorithm_is_rejected(tmp_path) -> None:
    path, _, _, _ = _save(tmp_path)

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path, expected_algorithm_id="svc")

    assert caught.value.code == "artifact_algorithm_mismatch"


def test_registered_digest_and_size_are_checked_independently_of_the_manifest(tmp_path) -> None:
    path, manifest, _, _ = _save(tmp_path)

    with pytest.raises(ModelArtifactError) as digest_error:
        load_model_artifact(path, expected_artifact_sha256="0" * 64)
    with pytest.raises(ModelArtifactError) as size_error:
        load_model_artifact(path, expected_artifact_size=manifest.artifact_size + 1)

    assert digest_error.value.code == "artifact_integrity_mismatch"
    assert size_error.value.code == "artifact_integrity_mismatch"


def test_registered_manifest_snapshot_is_checked_before_loading(tmp_path) -> None:
    path, manifest, _, _ = _save(tmp_path)
    expected = manifest.as_dict()
    expected["feature_names"] = ["unregistered_feature"]

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path, expected_manifest_metadata=expected)

    assert caught.value.code == "artifact_metadata_mismatch"


def test_library_version_mismatch_is_rejected(tmp_path) -> None:
    path, _, _, _ = _save(tmp_path)
    manifest_path = tmp_path / "model.skops.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["library_versions"]["scikit-learn"] = "0.0.0"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path)

    assert caught.value.code == "artifact_version_mismatch"


def test_manifest_cannot_expand_the_trust_allowlist(tmp_path) -> None:
    path, _, _, _ = _save(tmp_path)
    manifest_path = tmp_path / "model.skops.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["trusted_types"].append("builtins.eval")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path)

    assert caught.value.code == "artifact_manifest_invalid"


def test_invalid_manifest_matrix_format_is_rejected(tmp_path) -> None:
    path, _, _, _ = _save(tmp_path)
    manifest_path = tmp_path / "model.skops.manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["matrix_format"] = "pickle"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path)

    assert caught.value.code == "artifact_manifest_invalid"


def test_manifest_missing_or_invalid_is_rejected(tmp_path) -> None:
    path = tmp_path / "missing.skops"
    path.write_bytes(b"not an artifact")

    with pytest.raises(ModelArtifactError) as caught:
        load_model_artifact(path)

    assert caught.value.code == "artifact_manifest_invalid"


def test_prediction_sample_is_required(tmp_path) -> None:
    result, _ = _trained_result()

    with pytest.raises(ModelArtifactError) as caught:
        save_model_artifact(
            result.fitted_pipeline,
            tmp_path / "model.skops",
            algorithm_id=result.algorithm_id,
            task_type=result.task_type,
            matrix_format=result.matrix_format,
            feature_names=result.feature_names,
            verification_features=pd.DataFrame(),
        )

    assert caught.value.code == "artifact_invalid_input"


@pytest.mark.parametrize("matrix_format", ["dense", "sparse"])
def test_catalog_compatibility_gate_round_trips_every_installed_estimator(
    tmp_path, matrix_format: str
) -> None:
    classification = _classification_frame()
    regression = pd.DataFrame(
        {
            "signal": range(80),
            "segment": ["a" if index % 2 else "b" for index in range(80)],
            "target": [float(index * 2 + (index % 3)) for index in range(80)],
        }
    )
    classification_config = _classification_config(matrix_format)
    regression_config = ExperimentPreviewConfig(
        task_type="regression",
        target_column="target",
        features=(
            FeaturePreparation("signal", "numeric", "median"),
            FeaturePreparation("segment", "categorical", "most_frequent"),
        ),
        split=SplitPreparation(random_seed=23, stratify=False),
        matrix_format=matrix_format,  # type: ignore[arg-type]
    )
    frames = {"classification": classification, "regression": regression}
    configs = {"classification": classification_config, "regression": regression_config}

    for spec in get_algorithm_catalog():
        if not spec.available or (matrix_format == "sparse" and not spec.sparse_supported):
            continue
        result = run_training_evaluation(frames[spec.task_type], configs[spec.task_type], spec.id)
        sample = (
            frames[spec.task_type].loc[:5, ["amount", "region"]]
            if spec.task_type == "classification"
            else frames[spec.task_type].loc[:5, ["signal", "segment"]]
        )
        path = tmp_path / f"{spec.id}-{matrix_format}.skops"
        save_model_artifact(
            result.fitted_pipeline,
            path,
            algorithm_id=spec.id,
            task_type=spec.task_type,
            matrix_format=result.matrix_format,
            feature_names=result.feature_names,
            verification_features=sample,
        )
        restored = load_model_artifact(path, expected_algorithm_id=spec.id)
        assert (restored.predict(sample) == result.fitted_pipeline.predict(sample)).all()


@pytest.mark.parametrize("matrix_format", ["dense", "sparse"])
@pytest.mark.parametrize("numeric_strategy", ["mean", "median", "constant", "drop_rows"])
@pytest.mark.parametrize("categorical_strategy", ["most_frequent", "constant", "drop_rows"])
@pytest.mark.parametrize("encoding", ["one_hot", "ordinal"])
def test_preprocessing_compatibility_grid_round_trips(
    tmp_path,
    matrix_format: str,
    numeric_strategy: str,
    categorical_strategy: str,
    encoding: str,
) -> None:
    frame = _classification_frame()
    frame.loc[0, "amount"] = None
    frame.loc[1, "region"] = None
    config = ExperimentPreviewConfig(
        task_type="classification",
        target_column="label",
        features=(
            FeaturePreparation("amount", "numeric", numeric_strategy, fill_value="0"),  # type: ignore[arg-type]
            FeaturePreparation(
                "region",
                "categorical",
                categorical_strategy,  # type: ignore[arg-type]
                fill_value="unknown",
                encoding=encoding,  # type: ignore[arg-type]
                ordinal_categories=("north", "south", "unknown"),
            ),
        ),
        split=SplitPreparation(random_seed=31, stratify=True),
        matrix_format=matrix_format,  # type: ignore[arg-type]
    )
    if matrix_format == "sparse" and encoding == "ordinal":
        with pytest.raises(ExperimentPreviewError) as caught:
            run_training_evaluation(frame, config, "logistic_regression")
        assert caught.value.code == "sparse_not_applicable"
        return
    result = run_training_evaluation(frame, config, "logistic_regression")
    sample = frame.loc[2:7, ["amount", "region"]].fillna({"amount": 0.0, "region": "unknown"})
    path = (
        tmp_path
        / f"preprocessing-{matrix_format}-{numeric_strategy}-{categorical_strategy}-{encoding}.skops"
    )

    save_model_artifact(
        result.fitted_pipeline,
        path,
        algorithm_id=result.algorithm_id,
        task_type=result.task_type,
        matrix_format=result.matrix_format,
        feature_names=result.feature_names,
        verification_features=sample,
    )
    restored = load_model_artifact(path)

    assert (restored.predict(sample) == result.fitted_pipeline.predict(sample)).all()

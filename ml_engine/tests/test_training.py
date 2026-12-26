"""Behavioral tests for the Phase 5 fit and evaluation pipeline."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import issparse
from sklearn.model_selection import train_test_split

from mccarthy_ml.algorithms import AlgorithmConfigurationError, get_algorithm_catalog
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    FeaturePreparation,
    SplitPreparation,
    build_experiment_preview,
)
from mccarthy_ml.training import TrainingPipelineError, run_training_evaluation


def _classification_frame(rows: int = 80) -> pd.DataFrame:
    values = np.arange(rows, dtype=np.float64)
    return pd.DataFrame(
        {
            "amount": values,
            "region": ["north" if index % 3 else "south" for index in range(rows)],
            "label": ["yes" if index % 4 in {0, 1} else "no" for index in range(rows)],
        }
    )


def _classification_config(**overrides: object) -> ExperimentPreviewConfig:
    values: dict[str, object] = {
        "task_type": "classification",
        "target_column": "label",
        "features": (
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        ),
        "split": SplitPreparation(
            train_percent=60,
            validation_percent=20,
            test_percent=20,
            random_seed=17,
            stratify=True,
        ),
    }
    values.update(overrides)
    return ExperimentPreviewConfig(**values)  # type: ignore[arg-type]


def test_classification_fits_train_only_and_reports_each_partition() -> None:
    frame = _classification_frame()
    config = _classification_config()

    result = run_training_evaluation(frame, config, "logistic_regression")
    preview = build_experiment_preview(frame, config, preview_rows=1)

    assert result.split_rows == {"train": 48, "validation": 16, "test": 16}
    assert set(result.partitions) == {"train", "validation", "test"}
    assert result.partitions["train"].rows == 48
    assert result.partitions["validation"].rows == 16
    assert result.partitions["test"].rows == 16
    assert set(result.partitions["test"].metrics) >= {
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
        "roc_auc",
    }
    assert result.partitions["test"].confusion_matrix is not None
    assert result.partitions["test"].curves.keys() == {"roc", "precision_recall"}
    assert len(result.partitions["test"].curves["roc"]) <= 101
    assert len(result.partitions["test"].curves["precision_recall"]) <= 101
    assert result.feature_names == tuple(
        result.fitted_pipeline.named_steps["preprocessor"].get_feature_names_out()
    )
    assert result.feature_names == tuple(preview["feature_names"])
    assert all(
        np.isfinite(value)
        for partition in result.partitions.values()
        for value in partition.metrics.values()
    )
    assert result.as_dict()["algorithm_id"] == "logistic_regression"
    assert "fitted_pipeline" not in result.as_dict()
    json.dumps(result.as_dict(), allow_nan=False)
    repeated = run_training_evaluation(frame, config, "logistic_regression")
    assert repeated.as_dict() == result.as_dict()


def test_training_callbacks_report_stages_preparation_and_safe_batches() -> None:
    stages: list[str] = []
    preparation: list[dict[str, object]] = []
    checkpoints: list[None] = []

    result = run_training_evaluation(
        _classification_frame(),
        _classification_config(),
        "logistic_regression",
        on_stage=stages.append,
        on_prepared=preparation.append,
        on_checkpoint=lambda: checkpoints.append(None),
    )

    assert stages == ["preparing", "fitting", "evaluating"]
    assert len(preparation) == 1
    assert preparation[0]["matrix_format"] == result.matrix_format
    assert preparation[0]["split_rows"] == result.split_rows
    # Checkpoints run before fitting/evaluation and once for each prediction batch.
    assert len(checkpoints) >= 5


def test_preparation_callback_can_stop_before_any_estimator_is_constructed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_builder(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Estimator construction must not begin before worker admission is revalidated.")

    monkeypatch.setattr("mccarthy_ml.training.build_estimator", unexpected_builder)

    def reject_prepared(_preview: dict[str, object]) -> None:
        raise TrainingPipelineError("admission_changed", "Worker limits changed.")

    with pytest.raises(TrainingPipelineError, match="Worker limits changed"):
        run_training_evaluation(
            _classification_frame(),
            _classification_config(),
            "logistic_regression",
            on_prepared=reject_prepared,
        )


def test_validation_and_test_rows_do_not_change_training_imputer_statistics() -> None:
    frame = _classification_frame(40)
    frame.loc[:, "amount"] = 1.0
    _, held_out_indexes = train_test_split(
        frame.index,
        test_size=0.30,
        random_state=42,
        stratify=frame["label"],
    )
    frame.loc[held_out_indexes[0], "amount"] = 1_000_000.0
    config = _classification_config(
        split=SplitPreparation(
            train_percent=70,
            validation_percent=0,
            test_percent=30,
            random_seed=42,
            stratify=True,
        )
    )

    result = run_training_evaluation(frame, config, "logistic_regression")

    numeric_pipeline = result.fitted_pipeline.named_steps["preprocessor"].named_transformers_[
        "amount"
    ]
    assert numeric_pipeline.named_steps["imputer"].statistics_[0] == pytest.approx(1.0)
    assert result.split_rows["validation"] == 0
    assert "validation" not in result.partitions


def test_sparse_training_pipeline_keeps_sparse_matrix_at_inference() -> None:
    config = _classification_config(matrix_format="sparse")
    result = run_training_evaluation(_classification_frame(), config, "logistic_regression")
    sample = _classification_frame().loc[:4, ["amount", "region"]]

    transformed = result.fitted_pipeline[:-1].transform(sample)

    assert result.matrix_format == "sparse"
    assert issparse(transformed)
    assert transformed.getformat() == "csr"


def test_svc_uses_decision_scores_for_binary_roc_without_probability_mode() -> None:
    result = run_training_evaluation(
        _classification_frame(), _classification_config(), "svc", {"kernel": "linear"}
    )

    assert "roc_auc" in result.partitions["test"].metrics
    assert "roc" in result.partitions["test"].curves


def test_multiclass_classification_reports_one_vs_rest_macro_auc() -> None:
    rows = 90
    frame = pd.DataFrame(
        {
            "amount": np.arange(rows, dtype=np.float64),
            "region": ["north" if index % 2 else "south" for index in range(rows)],
            "label": [f"class-{index % 3}" for index in range(rows)],
        }
    )

    result = run_training_evaluation(frame, _classification_config(), "logistic_regression")

    assert "roc_auc_ovr_macro" in result.partitions["test"].metrics
    assert result.partitions["test"].curves == {}


def test_multiclass_svc_does_not_misuse_decision_margins_as_probabilities() -> None:
    rows = 90
    frame = pd.DataFrame(
        {
            "amount": np.arange(rows, dtype=np.float64),
            "region": ["north" if index % 2 else "south" for index in range(rows)],
            "label": [f"class-{index % 3}" for index in range(rows)],
        }
    )

    result = run_training_evaluation(frame, _classification_config(), "svc")

    assert "roc_auc_ovr_macro" not in result.partitions["test"].metrics
    assert result.partitions["test"].curves == {}


def test_regression_reports_finite_metrics_and_bounded_test_curves() -> None:
    rows = 120
    frame = pd.DataFrame(
        {
            "signal": np.linspace(0, 20, rows),
            "segment": ["a" if index % 2 else "b" for index in range(rows)],
            "target": np.linspace(0, 20, rows) * 3
            + [2 if index % 2 else -2 for index in range(rows)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="regression",
        target_column="target",
        features=(
            FeaturePreparation("signal", "numeric", "median"),
            FeaturePreparation("segment", "categorical", "most_frequent"),
        ),
        split=SplitPreparation(
            train_percent=70,
            validation_percent=10,
            test_percent=20,
            random_seed=29,
            stratify=False,
        ),
    )

    result = run_training_evaluation(frame, config, "linear_regression")

    test = result.partitions["test"]
    assert set(test.metrics) == {"mae", "mse", "rmse", "r2"}
    assert test.metrics["mae"] >= 0
    assert test.metrics["mse"] >= 0
    assert test.metrics["rmse"] >= 0
    assert "actual_vs_predicted" in test.curves
    assert "residuals_vs_predicted" in test.curves
    assert len(test.curves["actual_vs_predicted"]) <= 200
    assert test.confusion_matrix is None


def test_sparse_incompatible_estimator_options_are_rejected_before_fit() -> None:
    with pytest.raises(AlgorithmConfigurationError) as caught:
        run_training_evaluation(
            _classification_frame(),
            _classification_config(matrix_format="sparse"),
            "knn_classifier",
            {"algorithm": "kd_tree"},
        )

    assert caught.value.code == "incompatible_matrix_format"


def test_algorithm_task_mismatch_is_rejected_before_fit() -> None:
    with pytest.raises(AlgorithmConfigurationError) as caught:
        run_training_evaluation(
            _classification_frame(), _classification_config(), "linear_regression"
        )

    assert caught.value.code == "task_type_mismatch"


@pytest.mark.parametrize("batch_rows", [0, -1, 4097, True])
def test_invalid_evaluation_batch_size_is_rejected(batch_rows: int) -> None:
    with pytest.raises(TrainingPipelineError) as caught:
        run_training_evaluation(
            _classification_frame(),
            _classification_config(),
            "logistic_regression",
            batch_rows=batch_rows,
        )

    assert caught.value.code == "invalid_batch_size"


def test_datasets_with_drop_rows_are_cleaned_before_model_fitting() -> None:
    frame = _classification_frame(60)
    frame.loc[0, "region"] = None
    config = _classification_config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "drop_rows"),
        )
    )

    result = run_training_evaluation(frame, config, "logistic_regression")

    assert sum(result.split_rows.values()) == 59


@pytest.mark.parametrize("matrix_format", ["dense", "sparse"])
def test_every_installed_catalog_estimator_trains_and_evaluates(matrix_format: str) -> None:
    classification = _classification_frame(48)
    regression = pd.DataFrame(
        {
            "signal": np.linspace(0, 12, 48),
            "segment": ["a" if index % 2 else "b" for index in range(48)],
            "target": np.linspace(0, 12, 48) * 2.5
            + [1 if index % 2 else -1 for index in range(48)],
        }
    )
    configurations = {
        "classification": _classification_config(
            split=SplitPreparation(
                train_percent=70,
                validation_percent=0,
                test_percent=30,
                random_seed=7,
                stratify=True,
            ),
            matrix_format=matrix_format,
        ),
        "regression": ExperimentPreviewConfig(
            task_type="regression",
            target_column="target",
            features=(
                FeaturePreparation("signal", "numeric", "mean"),
                FeaturePreparation("segment", "categorical", "most_frequent"),
            ),
            split=SplitPreparation(random_seed=7, stratify=False),
            matrix_format=matrix_format,
        ),
    }
    frames = {"classification": classification, "regression": regression}

    for spec in get_algorithm_catalog():
        if not spec.available:
            continue
        result = run_training_evaluation(
            frames[spec.task_type],
            configurations[spec.task_type],
            spec.id,
        )
        assert result.algorithm_id == spec.id
        assert result.matrix_format == matrix_format
        assert set(result.partitions) == {"train", "test"}
        assert result.partitions["test"].metrics

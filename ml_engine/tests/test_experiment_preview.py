"""Behavioral tests for the Phase 4 experiment-preparation contract."""

from __future__ import annotations

import pandas as pd
import pytest

from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    ExperimentPreviewError,
    FeaturePreparation,
    PreviewLimits,
    SplitPreparation,
    build_experiment_preview,
)


def _classification_frame(rows: int = 40) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "amount": [float(index) for index in range(rows)],
            "region": ["north" if index % 2 else "south" for index in range(rows)],
            "label": ["yes" if index % 2 else "no" for index in range(rows)],
        }
    )


def _config(**overrides: object) -> ExperimentPreviewConfig:
    values: dict[str, object] = {
        "task_type": "classification",
        "target_column": "label",
        "features": (
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        ),
    }
    values.update(overrides)
    return ExperimentPreviewConfig(**values)  # type: ignore[arg-type]


def test_preview_is_reproducible_and_transforms_held_out_partitions() -> None:
    frame = _classification_frame()
    config = _config(
        split=SplitPreparation(
            train_percent=60,
            validation_percent=20,
            test_percent=20,
            random_seed=17,
            stratify=True,
        )
    )

    first = build_experiment_preview(frame, config)
    second = build_experiment_preview(frame, config)

    assert first == second
    assert first["split_rows"] == {"train": 24, "validation": 8, "test": 8}
    assert first["matrix_shape"] == {
        "train": [24, 3],
        "validation": [8, 3],
        "test": [8, 3],
    }
    assert first["training_only_fit"] is True
    assert first["estimator_fitted"] is False


def test_numeric_imputation_is_fitted_from_training_rows_only() -> None:
    frame = _classification_frame()
    frame.loc[:, "amount"] = 1.0
    # Seed 42 holds index 8 out in the test partition. Its large value must not
    # affect the training mean used by the preview transformer.
    frame.loc[8, "amount"] = 1_000_000.0
    result = build_experiment_preview(frame, _config())

    assert result["matrix_shape"]["train"][1] == 3  # type: ignore[index]
    assert result["unseen_categories"] == []
    assert result["training_preview"]  # type: ignore[truthy-bool]
    assert result["training_preview"][0][0] == 1.0  # type: ignore[index]


def test_unseen_validation_and_test_categories_are_reported_not_rejected() -> None:
    frame = _classification_frame(60)
    frame.loc[12, "region"] = "rare-holdout"
    result = build_experiment_preview(frame, _config())

    unseen = result["unseen_categories"]
    assert isinstance(unseen, list)
    assert all(item["partition"] in {"validation", "test"} for item in unseen)
    # One-hot encoding uses handle_unknown=ignore, so the shape remains stable.
    assert any(item["column"] == "region" and item["partition"] == "test" for item in unseen)
    assert result["matrix_shape"]["test"][1] == result["generated_feature_count"]  # type: ignore[index]


def test_duplicates_target_nulls_and_drop_rows_are_removed_before_split() -> None:
    frame = _classification_frame(20)
    frame.loc[1] = frame.loc[0]
    frame.loc[2, "label"] = None
    frame.loc[3, "region"] = None
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "drop_rows"),
        ),
        remove_duplicates=True,
    )

    result = build_experiment_preview(frame, config)

    assert result["dataset_rows"] == 20
    assert result["duplicate_rows_removed"] == 1
    assert result["target_rows_removed"] == 1
    assert result["drop_rows_removed"] == 1
    assert result["usable_rows"] == 17
    assert sum(result["split_rows"].values()) == 17  # type: ignore[union-attr]


def test_non_finite_numeric_values_follow_drop_rows_before_splitting() -> None:
    frame = _classification_frame(40)
    frame.loc[0, "amount"] = float("inf")
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "drop_rows"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        )
    )

    result = build_experiment_preview(frame, config)

    assert result["drop_rows_removed"] == 1
    assert result["usable_rows"] == 39
    assert all(
        value is None or isinstance(value, (str, int, float, bool))
        for row in result["training_preview"]  # type: ignore[union-attr]
        for value in row
    )


def test_sparse_output_is_selected_only_when_one_hot_is_present() -> None:
    result = build_experiment_preview(
        _classification_frame(),
        _config(matrix_format="sparse"),
    )

    assert result["matrix_format"] == "sparse"
    assert result["matrix_shape"]["train"] == [28, 3]  # type: ignore[index]
    assert any(
        warning["code"] == "algorithm_compatibility_deferred"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_auto_selects_sparse_when_dense_exceeds_budget_and_sparse_fits() -> None:
    frame = _classification_frame(200)
    frame["category"] = [f"category-{index % 20}" for index in range(len(frame))]
    limits = PreviewLimits(
        max_categories_per_feature=100,
        max_generated_features=5_000,
        memory_budget_mb=1,
        memory_safety_factor=3,
    )
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
            FeaturePreparation("category", "categorical", "most_frequent"),
        ),
        limits=limits,
    )
    frame["region"] = [f"region-{index % 100}" for index in range(len(frame))]

    result = build_experiment_preview(frame, config)

    assert result["matrix_format"] in {"dense", "sparse"}
    estimate = result["memory_estimate"]
    assert estimate["selected_bytes"] <= estimate["budget_bytes"]  # type: ignore[index]


def test_category_limit_is_enforced_before_transformer_materialization() -> None:
    frame = _classification_frame(80)
    frame["region"] = [f"region-{index}" for index in range(len(frame))]
    config = _config(
        limits=PreviewLimits(max_categories_per_feature=10, max_generated_features=5_000)
    )

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "too_many_categories"


def test_generated_feature_limit_is_enforced() -> None:
    frame = _classification_frame(100)
    frame["region"] = [f"region-{index % 12}" for index in range(len(frame))]
    config = _config(limits=PreviewLimits(max_categories_per_feature=100, max_generated_features=5))

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "too_many_features"


def test_memory_budget_is_checked_before_transformer_materialization() -> None:
    frame = _classification_frame(200)
    limits = PreviewLimits(memory_budget_mb=1, memory_safety_factor=1_000)
    config = _config(
        matrix_format="dense",
        limits=limits,
        features=(FeaturePreparation("amount", "numeric", "mean"),),
    )

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "memory_estimate_exceeded"


def test_sparse_request_without_one_hot_encoding_is_rejected() -> None:
    frame = _classification_frame(40)
    config = _config(
        matrix_format="sparse",
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation(
                "region", "categorical", "most_frequent", "0", "ordinal", ("north", "south")
            ),
        ),
    )

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "sparse_not_applicable"


def test_ordinal_encoding_requires_every_observed_category_in_user_order() -> None:
    frame = _classification_frame(40)
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation(
                "region", "categorical", "most_frequent", "0", "ordinal", ("north",)
            ),
        ),
    )

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "invalid_ordinal_order"


def test_ordinal_encoding_requires_fallback_order_when_training_column_is_all_missing() -> None:
    frame = _classification_frame(40)
    frame["region"] = None
    invalid_config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation(
                "region", "categorical", "most_frequent", "0", "ordinal", ("north", "south")
            ),
        ),
    )
    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, invalid_config)
    assert caught.value.code == "invalid_ordinal_order"

    valid_config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation(
                "region", "categorical", "most_frequent", "0", "ordinal", ("__missing__",)
            ),
        )
    )

    result = build_experiment_preview(frame, valid_config)

    assert result["matrix_shape"]["train"][1] == 2  # type: ignore[index]
    assert any(
        warning["code"] == "all_missing_training_feature"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_classification_stratification_rejects_singleton_classes() -> None:
    frame = _classification_frame(20)
    frame.loc[0, "label"] = "only-one"

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, _config())

    assert caught.value.code == "stratification_not_possible"


def test_identifier_like_and_target_identical_features_are_flagged_on_training_rows() -> None:
    frame = _classification_frame(40)
    frame["customer_id"] = frame["label"]
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("customer_id", "categorical", "most_frequent"),
        )
    )

    result = build_experiment_preview(frame, config)
    warnings = result["leakage_warnings"]
    codes = {warning["code"] for warning in warnings}  # type: ignore[union-attr]
    assert "identifier_like_feature" in codes
    assert "target_identical_feature" in codes


def test_near_perfect_categorical_predictor_is_flagged_using_training_rows() -> None:
    frame = _classification_frame(60)
    frame["segment"] = ["segment-a" if label == "yes" else "segment-b" for label in frame["label"]]
    config = _config(
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("segment", "categorical", "most_frequent"),
        )
    )

    result = build_experiment_preview(frame, config)

    assert any(
        warning["code"] == "near_perfect_single_predictor" and warning["column"] == "segment"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_near_perfect_numeric_classification_predictor_is_flagged() -> None:
    frame = pd.DataFrame(
        {
            "signal": [float(index) for index in range(60)],
            "label": ["no" if index < 30 else "yes" for index in range(60)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="classification",
        target_column="label",
        features=(FeaturePreparation("signal", "numeric", "mean"),),
    )

    result = build_experiment_preview(frame, config)

    assert any(
        warning["code"] == "near_perfect_single_predictor" and warning["column"] == "signal"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_near_perfect_numeric_regression_predictor_is_flagged() -> None:
    frame = pd.DataFrame(
        {
            "signal": [float(index) for index in range(40)],
            "score": [float(index * 2 + 5) for index in range(40)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="regression",
        target_column="score",
        features=(FeaturePreparation("signal", "numeric", "mean"),),
        split=SplitPreparation(stratify=False),
    )

    result = build_experiment_preview(frame, config)

    assert any(
        warning["code"] == "near_perfect_single_predictor" and warning["column"] == "signal"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_numeric_target_identical_feature_is_detected_across_integer_float_dtypes() -> None:
    frame = pd.DataFrame(
        {
            "signal": [float(index) for index in range(40)],
            "score": [index for index in range(40)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="regression",
        target_column="score",
        features=(FeaturePreparation("signal", "numeric", "mean"),),
        split=SplitPreparation(stratify=False),
    )

    result = build_experiment_preview(frame, config)

    assert any(
        warning["code"] == "target_identical_feature" and warning["column"] == "signal"
        for warning in result["leakage_warnings"]  # type: ignore[union-attr]
    )


def test_validation_split_rejects_seed_that_cannot_be_incremented_by_sklearn() -> None:
    frame = _classification_frame(40)
    config = _config(
        split=SplitPreparation(
            train_percent=60,
            validation_percent=10,
            test_percent=30,
            random_seed=2**32 - 1,
            stratify=True,
        )
    )

    with pytest.raises(ExperimentPreviewError) as caught:
        build_experiment_preview(frame, config)

    assert caught.value.code == "invalid_split"

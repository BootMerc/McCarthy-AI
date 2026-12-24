"""Leakage-safe experiment preparation previews and pre-materialization estimates.

This module is deliberately independent of FastAPI, SQLAlchemy, Celery and Redis.
It accepts an in-memory frame supplied by the API boundary and returns a bounded,
JSON-friendly description of the prepared training data. No estimator is fitted.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Literal, NoReturn, cast

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
from scipy.sparse import csr_matrix, hstack, issparse  # type: ignore[import-untyped]
from sklearn.impute import SimpleImputer  # type: ignore[import-untyped]
from sklearn.model_selection import train_test_split  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder  # type: ignore[import-untyped]

TaskType = Literal["classification", "regression"]
MatrixFormat = Literal["auto", "dense", "sparse"]
MissingStrategy = Literal["mean", "median", "most_frequent", "constant", "drop_rows"]
CategoricalEncoding = Literal["one_hot", "ordinal"]

_IDENTIFIER_NAME = re.compile(r"(?:^|[_\s-])(id|uuid|guid|key)$|(?:Id|ID|Uuid|UUID|Guid|GUID|Key)$")


class ExperimentPreviewError(ValueError):
    """A stable, client-actionable experiment preparation rejection."""

    def __init__(self, code: str, message: str, *remedies: str) -> None:
        self.code = code
        self.message = message
        self.remedies = list(remedies) or ["Review the experiment configuration and try again."]
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class FeaturePreparation:
    name: str
    kind: Literal["numeric", "categorical"]
    missing_strategy: MissingStrategy
    fill_value: str = "0"
    encoding: CategoricalEncoding = "one_hot"
    ordinal_categories: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SplitPreparation:
    train_percent: float = 70
    validation_percent: float = 0
    test_percent: float = 30
    random_seed: int = 42
    stratify: bool = True


@dataclass(frozen=True, slots=True)
class PreviewLimits:
    max_categories_per_feature: int = 100
    max_generated_features: int = 5_000
    memory_budget_mb: int = 2_560
    memory_safety_factor: float = 3.0


@dataclass(frozen=True, slots=True)
class ExperimentPreviewConfig:
    task_type: TaskType
    target_column: str
    features: tuple[FeaturePreparation, ...]
    split: SplitPreparation = SplitPreparation()
    remove_duplicates: bool = False
    matrix_format: MatrixFormat = "auto"
    limits: PreviewLimits = PreviewLimits()


@dataclass(frozen=True, slots=True)
class _ExperimentPartitions:
    dataset_rows: int
    duplicate_rows_removed: int
    target_rows_removed: int
    drop_rows_removed: int
    usable_rows: int
    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame


def _reject(code: str, message: str, *remedies: str) -> NoReturn:
    raise ExperimentPreviewError(code, message, *remedies)


def _validate_config(frame: pd.DataFrame, config: ExperimentPreviewConfig) -> None:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        _reject("empty_dataset", "The selected dataset has no rows to prepare.")
    if not config.target_column or config.target_column not in frame.columns:
        _reject("invalid_target", "The selected target column is not present in this dataset.")
    if not config.features:
        _reject("no_features", "Select at least one input feature in addition to the target.")
    names = [feature.name for feature in config.features]
    if len(names) != len(set(names)):
        _reject("duplicate_features", "A feature was selected more than once.")
    if config.target_column in names:
        _reject("target_as_feature", "The target column cannot also be an input feature.")
    missing = sorted(set([config.target_column, *names]) - set(frame.columns))
    if missing:
        _reject("invalid_features", f"Dataset columns are missing: {', '.join(missing)}.")

    split = config.split
    percentages = (split.train_percent, split.validation_percent, split.test_percent)
    if any(not math.isfinite(value) or value < 0 for value in percentages):
        _reject("invalid_split", "Split percentages must be finite and non-negative.")
    if split.train_percent <= 0 or split.test_percent <= 0:
        _reject("invalid_split", "Training and test splits must both be greater than zero.")
    if abs(sum(percentages) - 100) > 0.001:
        _reject("invalid_split", "Training, validation and test percentages must total 100%.")
    max_random_seed = 2**32 - 2 if split.validation_percent > 0 else 2**32 - 1
    if (
        not isinstance(split.random_seed, int)
        or isinstance(split.random_seed, bool)
        or not 0 <= split.random_seed <= max_random_seed
    ):
        _reject(
            "invalid_split",
            f"The random seed must be an integer between 0 and {max_random_seed} for the selected split configuration.",
        )
    if config.task_type == "regression" and split.stratify:
        _reject("invalid_split", "Stratification is available only for classification.")

    limits = config.limits
    if (
        limits.max_categories_per_feature <= 0
        or limits.max_generated_features <= 0
        or limits.memory_budget_mb <= 0
        or not math.isfinite(limits.memory_safety_factor)
        or limits.memory_safety_factor < 1
    ):
        _reject("invalid_limits", "The effective experiment resource limits are invalid.")
    if config.matrix_format not in {"auto", "dense", "sparse"}:
        _reject("invalid_matrix_format", "Choose auto, dense or sparse matrix output.")

    for feature in config.features:
        if feature.kind == "numeric":
            if feature.missing_strategy not in {"mean", "median", "constant", "drop_rows"}:
                _reject(
                    "invalid_preprocessing",
                    f"The missing-value strategy for {feature.name} is not supported for numeric data.",
                )
        else:
            if feature.missing_strategy not in {"most_frequent", "constant", "drop_rows"}:
                _reject(
                    "invalid_preprocessing",
                    f"The missing-value strategy for {feature.name} is not supported for categorical data.",
                )
            if feature.encoding == "ordinal":
                categories = feature.ordinal_categories
                if not categories or len(categories) != len(set(categories)):
                    _reject(
                        "invalid_ordinal_order",
                        f"Provide a non-empty, unique category order for {feature.name}.",
                    )
        if feature.missing_strategy == "constant" and not feature.fill_value.strip():
            _reject("invalid_preprocessing", f"Provide a replacement value for {feature.name}.")
        if feature.kind == "numeric" and feature.missing_strategy == "constant":
            try:
                number = float(feature.fill_value)
            except ValueError:
                _reject(
                    "invalid_preprocessing",
                    f"The numeric replacement for {feature.name} is invalid.",
                )
            if not math.isfinite(number):
                _reject(
                    "invalid_preprocessing",
                    f"The numeric replacement for {feature.name} must be finite.",
                )


def _split_frame(
    frame: pd.DataFrame, config: ExperimentPreviewConfig
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    split = config.split
    stratify = frame[config.target_column] if split.stratify else None
    try:
        if split.validation_percent == 0:
            train, test = train_test_split(
                frame,
                test_size=split.test_percent / 100,
                random_state=split.random_seed,
                stratify=stratify,
            )
            return train, frame.iloc[0:0].copy(), test

        train_validation, test = train_test_split(
            frame,
            test_size=split.test_percent / 100,
            random_state=split.random_seed,
            stratify=stratify,
        )
        train_validation_stratify = (
            train_validation[config.target_column] if split.stratify else None
        )
        train, validation = train_test_split(
            train_validation,
            test_size=split.validation_percent / (split.train_percent + split.validation_percent),
            random_state=split.random_seed + 1,
            stratify=train_validation_stratify,
        )
        return train, validation, test
    except ValueError as exc:
        detail = str(exc).splitlines()[0]
        if split.stratify:
            _reject(
                "stratification_not_possible",
                "The requested split cannot preserve every class in each required partition. "
                + detail,
                "Increase the number of rows per class, change the split percentages, or turn stratification off.",
            )
        _reject(
            "invalid_split",
            "The dataset is too small for the requested train, validation and test split. "
            + detail,
            "Use fewer partitions or adjust the split percentages.",
        )


def _prepare_imputer(feature: FeaturePreparation, training: pd.Series) -> SimpleImputer:
    strategy = feature.missing_strategy
    if strategy == "drop_rows":
        # Missing rows were already removed before the split. Keep the transformer
        # valid for the no-missing training column without replaying row deletion.
        strategy = "mean" if feature.kind == "numeric" else "most_frequent"
    if strategy == "constant":
        fill: str | float = (
            float(feature.fill_value) if feature.kind == "numeric" else feature.fill_value
        )
        return SimpleImputer(strategy="constant", fill_value=fill, keep_empty_features=True)
    if training.isna().all():
        # The statistic is not learnable from training data. Use a documented neutral
        # fallback instead of silently dropping this feature from the matrix.
        fill = 0.0 if feature.kind == "numeric" else "__missing__"
        return SimpleImputer(strategy="constant", fill_value=fill, keep_empty_features=True)
    return SimpleImputer(strategy=strategy, keep_empty_features=True)


def _build_feature_pipeline(
    feature: FeaturePreparation,
    training: pd.Series,
    matrix_format: Literal["dense", "sparse"],
) -> Pipeline:
    """Build the exact per-column transformation used by preview and training."""
    steps: list[tuple[str, object]] = [("imputer", _prepare_imputer(feature, training))]
    if feature.kind == "categorical":
        if feature.encoding == "one_hot":
            encoder = OneHotEncoder(
                handle_unknown="ignore", sparse_output=matrix_format == "sparse"
            )
        else:
            encoder = OrdinalEncoder(
                categories=[list(feature.ordinal_categories)],
                handle_unknown="use_encoded_value",
                unknown_value=-1,
                dtype=np.float64,
            )
        steps.append(("encoder", encoder))
    return Pipeline(steps)


def _prepare_partitions(
    frame: pd.DataFrame, config: ExperimentPreviewConfig
) -> _ExperimentPartitions:
    """Apply the dataset-level contract and deterministic split shared with training."""
    selected_columns = [feature.name for feature in config.features]
    working = frame.loc[:, [*selected_columns, config.target_column]].copy(deep=False)
    dataset_rows = len(working)
    for feature in config.features:
        if feature.kind == "numeric":
            working[feature.name] = pd.to_numeric(working[feature.name], errors="coerce").replace(
                [np.inf, -np.inf], np.nan
            )
        else:
            working[feature.name] = (
                working[feature.name]
                .map(lambda value: str(value) if pd.notna(value) else np.nan)
                .astype(object)
            )

    duplicate_rows_removed = 0
    if config.remove_duplicates:
        before = len(working)
        working = working.drop_duplicates(ignore_index=True)
        duplicate_rows_removed = before - len(working)

    target = working[config.target_column]
    if config.task_type == "regression":
        numeric_target = pd.to_numeric(target, errors="coerce")
        valid_target = numeric_target.notna() & np.isfinite(numeric_target.astype(float))
        working[config.target_column] = numeric_target
    else:
        valid_target = target.notna()
    target_rows_removed = int((~valid_target).sum())
    working = working.loc[valid_target].copy()

    drop_columns = [
        feature.name for feature in config.features if feature.missing_strategy == "drop_rows"
    ]
    dropped_feature_rows = (
        int(working[drop_columns].isna().any(axis=1).sum()) if drop_columns else 0
    )
    if drop_columns:
        working = working.dropna(subset=drop_columns).copy()

    if len(working) < 2:
        _reject(
            "insufficient_rows", "Fewer than two usable rows remain after dataset-level cleaning."
        )
    if config.task_type == "regression":
        if not pd.api.types.is_numeric_dtype(working[config.target_column]):
            _reject("invalid_target_type", "Regression requires a numeric target column.")
    elif working[config.target_column].nunique(dropna=True) < 2:
        _reject("invalid_target_classes", "Classification requires at least two target classes.")

    if config.split.stratify:
        counts = working[config.target_column].value_counts(dropna=True)
        if not counts.empty and int(counts.min()) < 2:
            _reject(
                "stratification_not_possible",
                "Every target class must contain at least two rows before stratification.",
                "Add rows to the rare class or explicitly turn stratification off.",
            )

    train, validation, test = _split_frame(working, config)
    if train.empty or test.empty or (config.split.validation_percent > 0 and validation.empty):
        _reject("invalid_split", "Every requested data partition must contain at least one row.")

    return _ExperimentPartitions(
        dataset_rows=dataset_rows,
        duplicate_rows_removed=duplicate_rows_removed,
        target_rows_removed=target_rows_removed,
        drop_rows_removed=dropped_feature_rows,
        usable_rows=len(working),
        train=train,
        validation=validation,
        test=test,
    )


def _memory_estimates(
    *, rows: int, numeric_count: int, categorical_count: int, width: int, limits: PreviewLimits
) -> tuple[int, int, int]:
    dense = math.ceil(rows * width * 8 * limits.memory_safety_factor)
    sparse = math.ceil(
        (rows * (numeric_count + categorical_count) * 12 + (rows + 1) * 4)
        * limits.memory_safety_factor
    )
    budget = limits.memory_budget_mb * 1024 * 1024
    return dense, sparse, budget


def _validate_partition_transform(
    transformers: list[tuple[FeaturePreparation, Pipeline]],
    features: pd.DataFrame,
    matrix_format: Literal["dense", "sparse"],
    *,
    batch_rows: int = 256,
) -> None:
    """Exercise a fitted transformer in bounded batches without retaining full matrices."""
    for start in range(0, len(features), batch_rows):
        batch = features.iloc[start : start + batch_rows]
        transformed = _transform_feature_batch(transformers, batch, matrix_format)
        del transformed


def _transform_feature_batch(
    transformers: list[tuple[FeaturePreparation, Pipeline]],
    frame: pd.DataFrame,
    matrix_format: Literal["dense", "sparse"],
) -> np.ndarray | csr_matrix:
    """Transform one bounded batch and combine per-feature outputs."""
    outputs: list[np.ndarray | csr_matrix] = []
    for feature, transformer in transformers:
        output: Any = transformer.transform(frame[[feature.name]])
        if matrix_format == "sparse":
            outputs.append(cast(csr_matrix, output) if issparse(output) else csr_matrix(output))
        else:
            dense_output = cast(Any, output).toarray() if issparse(output) else output
            outputs.append(np.asarray(dense_output))
    if matrix_format == "sparse":
        return hstack(outputs, format="csr")
    return np.hstack(outputs)


def _json_value(value: object) -> str | int | float | bool | None:
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    return str(value)


def _leakage_warnings(
    training: pd.DataFrame, config: ExperimentPreviewConfig
) -> list[dict[str, str]]:
    target = training[config.target_column]
    warnings: list[dict[str, str]] = []
    for feature in config.features:
        values = training[feature.name]
        if _IDENTIFIER_NAME.search(feature.name):
            warnings.append(
                {
                    "code": "identifier_like_feature",
                    "column": feature.name,
                    "message": "The feature name looks like an identifier. Review whether it could leak row identity.",
                }
            )
        if feature.kind == "numeric":
            numeric_values = pd.to_numeric(values, errors="coerce")
            numeric_target = pd.to_numeric(target, errors="coerce")
            same_values = bool(
                numeric_values.notna().all()
                and numeric_target.notna().all()
                and np.array_equal(numeric_values.to_numpy(), numeric_target.to_numpy())
            )
        else:
            same_values = (
                values.map(str)
                .reset_index(drop=True)
                .equals(target.map(str).reset_index(drop=True))
            )
        if values.notna().all() and same_values:
            warnings.append(
                {
                    "code": "target_identical_feature",
                    "column": feature.name,
                    "message": "This training feature is identical to the target.",
                }
            )
            continue

        if config.task_type == "classification":
            if feature.kind == "numeric":
                paired = (
                    pd.DataFrame(
                        {
                            "feature": pd.to_numeric(values, errors="coerce"),
                            "target": target,
                        }
                    )
                    .replace([np.inf, -np.inf], np.nan)
                    .dropna()
                )
                unique_values = int(paired["feature"].nunique())
                if unique_values > 1:
                    paired["feature"] = pd.qcut(
                        paired["feature"],
                        q=min(20, unique_values),
                        duplicates="drop",
                    )
            else:
                paired = pd.DataFrame({"feature": values, "target": target}).dropna()
            category_count = int(paired["feature"].nunique())
            if (
                2 <= category_count <= min(config.limits.max_categories_per_feature, 50)
                and len(paired) >= 10
            ):
                dominant_matches = int(
                    paired.groupby("feature", observed=True)["target"]
                    .value_counts()
                    .groupby(level=0)
                    .max()
                    .sum()
                )
                if dominant_matches / len(paired) >= 0.995:
                    warnings.append(
                        {
                            "code": "near_perfect_single_predictor",
                            "column": feature.name,
                            "message": "This feature almost completely determines the target within the training split. Check for target leakage or post-outcome information.",
                        }
                    )
        elif feature.kind == "numeric":
            paired = (
                pd.DataFrame(
                    {
                        "feature": pd.to_numeric(values, errors="coerce"),
                        "target": pd.to_numeric(target, errors="coerce"),
                    }
                )
                .replace([np.inf, -np.inf], np.nan)
                .dropna()
            )
            if len(paired) >= 10 and paired["feature"].nunique() > 1:
                correlation = paired["feature"].corr(paired["target"])
                if pd.notna(correlation) and abs(float(correlation)) >= 0.999:
                    warnings.append(
                        {
                            "code": "near_perfect_single_predictor",
                            "column": feature.name,
                            "message": "This numeric feature has an almost perfect linear relationship with the target in the training split. Check for target leakage or a derived target proxy.",
                        }
                    )
    return warnings


def build_experiment_preview(
    frame: pd.DataFrame,
    config: ExperimentPreviewConfig,
    *,
    preview_rows: int = 8,
) -> dict[str, object]:
    """Prepare a deterministic split and bounded preview without fitting an estimator.

    Dataset-level duplicate/drop-row/target cleanup runs before splitting. Imputers and
    encoders are fitted against training rows only, then the same fitted transformer is
    applied separately to validation and test. Resource limits are enforced before any
    transformed matrix is materialized.
    """
    _validate_config(frame, config)
    if preview_rows < 1 or preview_rows > 25:
        _reject(
            "invalid_preview_limit", "The prepared-data preview must contain between 1 and 25 rows."
        )

    partitions = _prepare_partitions(frame, config)
    train = partitions.train
    validation = partitions.validation
    test = partitions.test
    dataset_rows = partitions.dataset_rows
    duplicate_rows_removed = partitions.duplicate_rows_removed
    target_rows_removed = partitions.target_rows_removed
    dropped_feature_rows = partitions.drop_rows_removed
    usable_rows = partitions.usable_rows

    numeric_features = [feature for feature in config.features if feature.kind == "numeric"]
    categorical_features = [feature for feature in config.features if feature.kind == "categorical"]
    category_counts: dict[str, int] = {}
    unseen_categories: list[dict[str, object]] = []
    generated_width = len(numeric_features)

    for feature in categorical_features:
        train_values = train[feature.name].dropna()
        categories = {str(value) for value in train_values.unique()}
        if feature.missing_strategy == "constant" and train[feature.name].isna().any():
            categories.add(feature.fill_value)
        elif not categories and feature.missing_strategy == "most_frequent":
            categories.add("__missing__")
        actual_values = {
            str(value)
            for partition in (train, validation, test)
            for value in partition[feature.name].dropna().unique()
        }
        if feature.encoding == "ordinal":
            ordered = set(feature.ordinal_categories)
            unknown_order = actual_values - ordered
            if unknown_order:
                _reject(
                    "invalid_ordinal_order",
                    f"The ordinal order for {feature.name} omits categories found in the dataset.",
                    "Add every observed category to the explicit ordinal order.",
                )
            if (
                feature.missing_strategy == "most_frequent"
                and train[feature.name].isna().all()
                and "__missing__" not in ordered
            ):
                _reject(
                    "invalid_ordinal_order",
                    f"The training split has no observed values for {feature.name}; include the fallback category __missing__ in its explicit ordinal order.",
                )
            if (
                feature.missing_strategy == "constant"
                and any(
                    partition[feature.name].isna().any() for partition in (train, validation, test)
                )
                and feature.fill_value not in ordered
            ):
                _reject(
                    "invalid_ordinal_order",
                    f"The ordinal order for {feature.name} must also include its missing-value replacement.",
                )
        cardinality = len(categories)
        category_counts[feature.name] = cardinality
        if cardinality > config.limits.max_categories_per_feature:
            _reject(
                "too_many_categories",
                f"Feature {feature.name} has {cardinality} training categories; the limit is {config.limits.max_categories_per_feature}.",
                "Exclude this feature or reduce its categories before previewing.",
            )
        if feature.encoding == "one_hot":
            generated_width += cardinality
        else:
            generated_width += 1

        train_category_values = {str(value) for value in train_values.unique()}
        if feature.missing_strategy == "constant" and train[feature.name].isna().any():
            train_category_values.add(feature.fill_value)
        for partition_name, partition in (("validation", validation), ("test", test)):
            if partition.empty:
                continue
            heldout = {str(value) for value in partition[feature.name].dropna().unique()}
            unseen = sorted(heldout - train_category_values)
            unseen_count = int(partition[feature.name].astype(str).isin(unseen).sum())
            if (
                feature.missing_strategy == "constant"
                and feature.fill_value not in train_category_values
            ):
                missing_fill_count = int(partition[feature.name].isna().sum())
                if missing_fill_count:
                    unseen = sorted({*unseen, feature.fill_value})
                    unseen_count += missing_fill_count
            if unseen:
                unseen_categories.append(
                    {
                        "column": feature.name,
                        "partition": partition_name,
                        "count": unseen_count,
                    }
                )

    if generated_width > config.limits.max_generated_features:
        _reject(
            "too_many_features",
            f"Preprocessing would generate {generated_width} features; the limit is {config.limits.max_generated_features}.",
            "Remove high-cardinality features or choose a lower-cardinality representation.",
        )

    dense_bytes, sparse_bytes, budget_bytes = _memory_estimates(
        rows=len(train),
        numeric_count=len(numeric_features),
        categorical_count=len(categorical_features),
        width=generated_width,
        limits=config.limits,
    )
    has_one_hot = any(feature.encoding == "one_hot" for feature in categorical_features)
    selected_format: Literal["dense", "sparse"]
    if config.matrix_format == "dense":
        selected_format = "dense"
    elif config.matrix_format == "sparse":
        if not has_one_hot:
            _reject(
                "sparse_not_applicable",
                "Sparse output requires at least one one-hot encoded feature.",
                "Choose one-hot encoding or use dense output.",
            )
        selected_format = "sparse"
    elif dense_bytes <= budget_bytes:
        selected_format = "dense"
    elif has_one_hot and sparse_bytes <= budget_bytes:
        selected_format = "sparse"
    else:
        _reject(
            "memory_estimate_exceeded",
            f"Neither matrix format fits the {config.limits.memory_budget_mb} MiB training budget (dense: {dense_bytes} bytes; sparse: {sparse_bytes} bytes).",
            "Reduce the number of rows or generated features, or increase the configured training memory budget.",
        )

    selected_bytes = dense_bytes if selected_format == "dense" else sparse_bytes
    if selected_bytes > budget_bytes:
        _reject(
            "memory_estimate_exceeded",
            f"The estimated {selected_format} training matrix requires {selected_bytes} bytes, above the {budget_bytes}-byte budget.",
            "Reduce the number of rows or generated features, or increase the configured training memory budget.",
        )

    fitted_transformers: list[tuple[FeaturePreparation, Pipeline]] = []
    feature_names: list[str] = []
    # Fit one feature pipeline at a time. This learns imputation statistics and encoder
    # categories without asking ColumnTransformer.fit() to build a full transformed
    # training matrix as an intermediate result.
    for feature in [*numeric_features, *categorical_features]:
        pipeline = _build_feature_pipeline(feature, train[feature.name], selected_format)
        pipeline.fit(train[[feature.name]])
        fitted_transformers.append((feature, pipeline))

        if feature.kind == "categorical" and feature.encoding == "one_hot":
            encoder_names = pipeline.named_steps["encoder"].get_feature_names_out([feature.name])
        else:
            encoder_names = [feature.name]
        feature_names.extend(f"{feature.name}__{name}" for name in encoder_names)

    training_preview_matrix = _transform_feature_batch(
        fitted_transformers, train.iloc[:preview_rows], selected_format
    )
    if issparse(training_preview_matrix):
        preview_values = cast(Any, training_preview_matrix).toarray().tolist()
    else:
        preview_values = np.asarray(training_preview_matrix).tolist()
    training_preview = [[_json_value(value) for value in row] for row in preview_values]

    validation_shape: list[int] | None = None
    if not validation.empty:
        _validate_partition_transform(fitted_transformers, validation, selected_format)
        validation_shape = [len(validation), len(feature_names)]

    _validate_partition_transform(fitted_transformers, test, selected_format)
    test_shape = [len(test), len(feature_names)]
    train_shape = [len(train), len(feature_names)]

    warnings = _leakage_warnings(train, config)
    for feature in config.features:
        if train[feature.name].isna().all():
            warnings.append(
                {
                    "code": "all_missing_training_feature",
                    "column": feature.name,
                    "message": "This feature is entirely missing in the training split; a fixed fallback value is used.",
                }
            )
    if selected_format == "sparse":
        warnings.append(
            {
                "code": "algorithm_compatibility_deferred",
                "column": "",
                "message": "Sparse estimator compatibility is checked when an algorithm and its options are selected.",
            }
        )

    return {
        "dataset_rows": dataset_rows,
        "duplicate_rows_removed": duplicate_rows_removed,
        "target_rows_removed": target_rows_removed,
        "drop_rows_removed": dropped_feature_rows,
        "usable_rows": usable_rows,
        "split_rows": {
            "train": len(train),
            "validation": len(validation),
            "test": len(test),
        },
        "matrix_format": selected_format,
        "matrix_shape": {
            "train": train_shape,
            "validation": validation_shape,
            "test": test_shape,
        },
        "generated_feature_count": generated_width,
        "training_category_counts": category_counts,
        "unseen_categories": unseen_categories,
        "memory_estimate": {
            "dense_bytes": dense_bytes,
            "sparse_bytes": sparse_bytes,
            "selected_bytes": selected_bytes,
            "budget_bytes": budget_bytes,
            "safety_factor": config.limits.memory_safety_factor,
        },
        "feature_names": feature_names,
        "training_preview": training_preview,
        "leakage_warnings": warnings,
        "split": {
            "train_percent": config.split.train_percent,
            "validation_percent": config.split.validation_percent,
            "test_percent": config.split.test_percent,
            "random_seed": config.split.random_seed,
            "stratified": config.split.stratify,
        },
        "training_only_fit": True,
        "estimator_fitted": False,
    }


__all__ = [
    "ExperimentPreviewConfig",
    "ExperimentPreviewError",
    "FeaturePreparation",
    "PreviewLimits",
    "SplitPreparation",
    "build_experiment_preview",
]

"""Framework-independent model fitting and held-out evaluation (Phase 5)."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
from scipy.sparse import csr_matrix  # type: ignore[import-untyped]
from sklearn.compose import ColumnTransformer  # type: ignore[import-untyped]
from sklearn.metrics import (  # type: ignore[import-untyped]
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import FunctionTransformer  # type: ignore[import-untyped]

from mccarthy_ml.algorithms import build_estimator
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    FeaturePreparation,
    _build_feature_pipeline,
    _prepare_partitions,
    build_experiment_preview,
)

TaskType = Literal["classification", "regression"]
_CURVE_POINT_LIMIT = 101
_REGRESSION_POINT_LIMIT = 200


class TrainingPipelineError(ValueError):
    """A stable failure raised while fitting or evaluating a model."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class PartitionEvaluation:
    """Metrics and bounded visual data for one data partition."""

    rows: int
    metrics: dict[str, float]
    confusion_matrix: list[list[int]] | None = None
    class_labels: list[str] | None = None
    curves: dict[str, list[dict[str, float]]] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "rows": self.rows,
            "metrics": dict(self.metrics),
            "confusion_matrix": self.confusion_matrix,
            "class_labels": self.class_labels,
            "curves": {name: list(points) for name, points in self.curves.items()},
        }


@dataclass(frozen=True, slots=True)
class TrainingResult:
    """Reproducible fit result and the fitted, inference-ready sklearn pipeline."""

    algorithm_id: str
    task_type: TaskType
    matrix_format: Literal["dense", "sparse"]
    feature_names: tuple[str, ...]
    split_rows: dict[str, int]
    memory_estimate: dict[str, int | float]
    partitions: dict[str, PartitionEvaluation]
    fitted_pipeline: Pipeline = field(repr=False, compare=False)
    verification_features: pd.DataFrame = field(repr=False, compare=False)

    def as_dict(self) -> dict[str, object]:
        """Return the bounded JSON-friendly result, excluding the fitted model object."""
        return {
            "algorithm_id": self.algorithm_id,
            "task_type": self.task_type,
            "matrix_format": self.matrix_format,
            "feature_names": list(self.feature_names),
            "split_rows": dict(self.split_rows),
            "memory_estimate": dict(self.memory_estimate),
            "partitions": {name: result.as_dict() for name, result in self.partitions.items()},
        }


def _finite_float(value: object) -> float:
    number = float(cast(Any, value))
    if not math.isfinite(number):
        raise TrainingPipelineError("non_finite_metric", "Evaluation produced a non-finite metric.")
    return number


def _sample_indices(length: int, maximum: int) -> np.ndarray[Any, np.dtype[np.int64]]:
    if length <= maximum:
        return np.arange(length, dtype=np.int64)
    return np.linspace(0, length - 1, num=maximum, dtype=np.int64)


def _evaluate_batches(
    pipeline: Pipeline,
    features: pd.DataFrame,
    *,
    batch_rows: int,
    on_checkpoint: Callable[[], None] | None = None,
) -> tuple[
    np.ndarray[Any, Any], np.ndarray[Any, Any] | None, Literal["probability", "decision"] | None
]:
    """Predict on bounded raw-data batches and retain only predictions and scores."""
    estimator: Any = pipeline.named_steps["estimator"]
    feature_pipeline = pipeline[:-1]
    prediction_batches: list[np.ndarray[Any, Any]] = []
    score_batches: list[np.ndarray[Any, Any]] = []
    score_method = getattr(estimator, "predict_proba", None)
    score_kind: Literal["probability", "decision"] | None = None
    if not callable(score_method):
        score_method = getattr(estimator, "decision_function", None)
        if callable(score_method):
            score_kind = "decision"
    else:
        score_kind = "probability"

    for start in range(0, len(features), batch_rows):
        if on_checkpoint is not None:
            on_checkpoint()
        batch = features.iloc[start : start + batch_rows]
        matrix = feature_pipeline.transform(batch)
        prediction_batches.append(np.asarray(estimator.predict(matrix)).reshape(-1))
        if callable(score_method):
            scores = np.asarray(score_method(matrix))
            if scores.ndim not in {1, 2}:
                raise TrainingPipelineError(
                    "invalid_estimator_scores",
                    "The selected estimator returned an unsupported score shape.",
                )
            score_batches.append(scores)
        del matrix

    predictions = np.concatenate(prediction_batches)
    if not score_batches:
        return predictions, None, None
    if score_batches[0].ndim == 1:
        scores = np.concatenate(score_batches)
    else:
        scores = np.concatenate(score_batches, axis=0)
    if not np.isfinite(scores).all():
        return predictions, None, None
    return predictions, scores, score_kind


def _ordered_classes(estimator: Any, actual: np.ndarray[Any, Any]) -> list[object]:
    classes = list(np.asarray(estimator.classes_).reshape(-1))
    unseen = [value for value in actual if value not in classes]
    classes.extend(sorted(set(unseen), key=lambda value: str(value)))
    return classes


def _classification_evaluation(
    actual: np.ndarray[Any, Any],
    predicted: np.ndarray[Any, Any],
    scores: np.ndarray[Any, Any] | None,
    score_kind: Literal["probability", "decision"] | None,
    estimator: Any,
    *,
    include_curves: bool,
) -> tuple[dict[str, float], list[list[int]], list[str], dict[str, list[dict[str, float]]]]:
    labels = _ordered_classes(estimator, actual)
    metrics = {
        "accuracy": _finite_float(accuracy_score(actual, predicted)),
        "precision_macro": _finite_float(
            precision_score(actual, predicted, labels=labels, average="macro", zero_division=0)
        ),
        "recall_macro": _finite_float(
            recall_score(actual, predicted, labels=labels, average="macro", zero_division=0)
        ),
        "f1_macro": _finite_float(
            f1_score(actual, predicted, labels=labels, average="macro", zero_division=0)
        ),
    }
    matrix = confusion_matrix(actual, predicted, labels=labels).astype(int).tolist()
    class_labels = [str(value) for value in labels]
    curves: dict[str, list[dict[str, float]]] = {}

    model_classes = list(np.asarray(estimator.classes_).reshape(-1))
    observed = list(pd.unique(actual))
    if (
        scores is not None
        and len(observed) == len(model_classes)
        and set(observed) == set(model_classes)
    ):
        if len(model_classes) == 2:
            binary_scores = scores[:, 1] if scores.ndim == 2 else scores
            binary_actual = (actual == model_classes[1]).astype(np.int8)
            metrics["roc_auc"] = _finite_float(roc_auc_score(binary_actual, binary_scores))
            if include_curves:
                false_positive, true_positive, _ = roc_curve(binary_actual, binary_scores)
                precision, recall, _ = precision_recall_curve(binary_actual, binary_scores)
                roc_indices = _sample_indices(len(false_positive), _CURVE_POINT_LIMIT)
                pr_indices = _sample_indices(len(precision), _CURVE_POINT_LIMIT)
                curves["roc"] = [
                    {
                        "false_positive_rate": _finite_float(false_positive[index]),
                        "true_positive_rate": _finite_float(true_positive[index]),
                    }
                    for index in roc_indices
                ]
                curves["precision_recall"] = [
                    {
                        "recall": _finite_float(recall[index]),
                        "precision": _finite_float(precision[index]),
                    }
                    for index in pr_indices
                ]
        elif (
            score_kind == "probability"
            and scores.ndim == 2
            and scores.shape[1] == len(model_classes)
        ):
            metrics["roc_auc_ovr_macro"] = _finite_float(
                roc_auc_score(
                    actual,
                    scores,
                    labels=model_classes,
                    multi_class="ovr",
                    average="macro",
                )
            )
    return metrics, matrix, class_labels, curves


def _regression_evaluation(
    actual: np.ndarray[Any, Any],
    predicted: np.ndarray[Any, Any],
    *,
    include_curves: bool,
) -> tuple[dict[str, float], dict[str, list[dict[str, float]]]]:
    actual_values = np.asarray(actual, dtype=np.float64)
    predicted_values = np.asarray(predicted, dtype=np.float64)
    residuals = actual_values - predicted_values
    mse = _finite_float(np.mean(np.square(residuals)))
    metrics = {
        "mae": _finite_float(np.mean(np.abs(residuals))),
        "mse": mse,
        "rmse": _finite_float(math.sqrt(mse)),
    }
    if len(actual_values) >= 2:
        metrics["r2"] = _finite_float(r2_score(actual_values, predicted_values))

    curves: dict[str, list[dict[str, float]]] = {}
    if include_curves:
        indices = _sample_indices(len(actual_values), _REGRESSION_POINT_LIMIT)
        curves["actual_vs_predicted"] = [
            {
                "actual": _finite_float(actual_values[index]),
                "predicted": _finite_float(predicted_values[index]),
            }
            for index in indices
        ]
        curves["residuals_vs_predicted"] = [
            {
                "predicted": _finite_float(predicted_values[index]),
                "residual": _finite_float(residuals[index]),
            }
            for index in indices
        ]
    return metrics, curves


def _evaluate_partition(
    pipeline: Pipeline,
    features: pd.DataFrame,
    target: pd.Series,
    task_type: TaskType,
    *,
    batch_rows: int,
    include_curves: bool,
    on_checkpoint: Callable[[], None] | None = None,
) -> PartitionEvaluation:
    predictions, scores, score_kind = _evaluate_batches(
        pipeline, features, batch_rows=batch_rows, on_checkpoint=on_checkpoint
    )
    actual = target.to_numpy()
    if len(predictions) != len(actual):
        raise TrainingPipelineError(
            "prediction_length_mismatch",
            "The estimator returned a different number of predictions than input rows.",
        )

    if task_type == "classification":
        metrics, matrix, labels, curves = _classification_evaluation(
            actual,
            predictions,
            scores,
            score_kind,
            pipeline.named_steps["estimator"],
            include_curves=include_curves,
        )
        return PartitionEvaluation(
            rows=len(actual),
            metrics=metrics,
            confusion_matrix=matrix,
            class_labels=labels,
            curves=curves,
        )

    numeric_predictions = np.asarray(predictions, dtype=np.float64)
    if not np.isfinite(numeric_predictions).all():
        raise TrainingPipelineError(
            "non_finite_predictions", "The estimator returned non-finite regression predictions."
        )
    metrics, curves = _regression_evaluation(
        np.asarray(actual, dtype=np.float64),
        numeric_predictions,
        include_curves=include_curves,
    )
    return PartitionEvaluation(rows=len(actual), metrics=metrics, curves=curves)


def run_training_evaluation(
    frame: pd.DataFrame,
    config: ExperimentPreviewConfig,
    algorithm_id: str,
    parameters: dict[str, object] | None = None,
    *,
    n_jobs: int = 1,
    batch_rows: int = 256,
    on_stage: Callable[[str], None] | None = None,
    on_prepared: Callable[[dict[str, object]], None] | None = None,
    on_checkpoint: Callable[[], None] | None = None,
) -> TrainingResult:
    """Fit the selected model on training rows and evaluate untouched partitions.

    This function has no API, database, broker or filesystem dependency. It reuses Phase 4's
    complete preparation validation and split contract. Only training rows fit preprocessing
    and the estimator; validation and test rows are transformed and predicted in bounded batches.
    The returned sklearn Pipeline contains the fitted preprocessing and estimator together.
    """
    if type(batch_rows) is not int or not 1 <= batch_rows <= 4_096:
        raise TrainingPipelineError(
            "invalid_batch_size", "batch_rows must be an integer between 1 and 4096."
        )

    # Reuse the complete Phase 4 preparation gate for cleaning, split feasibility, ordinal
    # category coverage, category/feature limits and the pre-materialization memory estimate.
    if on_stage is not None:
        on_stage("preparing")
    if on_checkpoint is not None:
        on_checkpoint()
    preview = build_experiment_preview(frame, config, preview_rows=1)
    if on_prepared is not None:
        on_prepared(preview)
    matrix_format = preview["matrix_format"]
    if matrix_format not in {"dense", "sparse"}:
        raise TrainingPipelineError(
            "invalid_matrix_format", "Preparation selected an invalid matrix format."
        )
    selected_format: Literal["dense", "sparse"] = matrix_format
    partitions = _prepare_partitions(frame, config)

    numeric_features = [feature for feature in config.features if feature.kind == "numeric"]
    categorical_features = [feature for feature in config.features if feature.kind == "categorical"]
    ordered_features: tuple[FeaturePreparation, ...] = tuple(
        [*numeric_features, *categorical_features]
    )
    transformations = [
        (
            feature.name,
            _build_feature_pipeline(feature, partitions.train[feature.name], selected_format),
            [feature.name],
        )
        for feature in ordered_features
    ]
    preprocessor = ColumnTransformer(
        transformers=transformations,
        remainder="drop",
        sparse_threshold=1.0 if selected_format == "sparse" else 0.0,
        verbose_feature_names_out=True,
    )

    estimator = build_estimator(
        algorithm_id,
        config.task_type,
        parameters,
        matrix_format=selected_format,
        random_state=config.split.random_seed,
        n_jobs=n_jobs,
    )
    pipeline_steps: list[tuple[str, object]] = [("preprocessor", preprocessor)]
    if selected_format == "sparse":
        pipeline_steps.append(
            (
                "ensure_sparse",
                FunctionTransformer(
                    csr_matrix,
                    accept_sparse=True,
                    feature_names_out="one-to-one",
                ),
            )
        )
    pipeline_steps.append(("estimator", estimator))
    fitted_pipeline = Pipeline(pipeline_steps)

    train_features = partitions.train.loc[:, [feature.name for feature in ordered_features]]
    train_target = partitions.train[config.target_column]
    verification_features = train_features.head(5).copy(deep=True)
    if on_stage is not None:
        on_stage("fitting")
    if on_checkpoint is not None:
        on_checkpoint()
    try:
        fitted_pipeline.fit(train_features, train_target.to_numpy())
    except MemoryError as exc:
        raise TrainingPipelineError(
            "training_memory_exceeded", "The training run exceeded the available memory budget."
        ) from exc
    except (TypeError, ValueError, FloatingPointError) as exc:
        detail = (
            str(exc).splitlines()[0]
            if str(exc)
            else "The estimator rejected the prepared training data."
        )
        raise TrainingPipelineError("fit_failed", f"Model fitting failed: {detail}") from exc

    try:
        feature_names = tuple(
            str(name)
            for name in fitted_pipeline.named_steps["preprocessor"].get_feature_names_out()
        )
    except (AttributeError, TypeError, ValueError) as exc:
        raise TrainingPipelineError(
            "feature_names_unavailable",
            "The fitted preprocessing pipeline could not describe its output features.",
        ) from exc

    if on_stage is not None:
        on_stage("evaluating")
    if on_checkpoint is not None:
        on_checkpoint()
    evaluations: dict[str, PartitionEvaluation] = {}
    partition_inputs = (
        ("train", partitions.train),
        ("validation", partitions.validation),
        ("test", partitions.test),
    )
    for name, partition in partition_inputs:
        if partition.empty:
            continue
        features = partition.loc[:, [feature.name for feature in ordered_features]]
        target = partition[config.target_column]
        try:
            evaluations[name] = _evaluate_partition(
                fitted_pipeline,
                features,
                target,
                config.task_type,
                batch_rows=batch_rows,
                include_curves=name == "test",
                on_checkpoint=on_checkpoint,
            )
        except MemoryError as exc:
            raise TrainingPipelineError(
                "evaluation_memory_exceeded",
                f"The {name} evaluation exceeded the available memory budget.",
            ) from exc
        except (TypeError, ValueError, FloatingPointError) as exc:
            detail = (
                str(exc).splitlines()[0]
                if str(exc)
                else "The estimator rejected an evaluation batch."
            )
            raise TrainingPipelineError(
                "evaluation_failed", f"The {name} evaluation failed: {detail}"
            ) from exc

    split_rows = {
        "train": len(partitions.train),
        "validation": len(partitions.validation),
        "test": len(partitions.test),
    }
    memory_estimate = preview["memory_estimate"]
    if not isinstance(memory_estimate, dict):
        raise TrainingPipelineError(
            "invalid_memory_estimate", "Preparation did not return a memory estimate."
        )

    return TrainingResult(
        algorithm_id=algorithm_id,
        task_type=config.task_type,
        matrix_format=selected_format,
        feature_names=feature_names,
        split_rows=split_rows,
        memory_estimate=memory_estimate,
        partitions=evaluations,
        fitted_pipeline=fitted_pipeline,
        verification_features=verification_features,
    )


__all__ = [
    "PartitionEvaluation",
    "TrainingPipelineError",
    "TrainingResult",
    "run_training_evaluation",
]

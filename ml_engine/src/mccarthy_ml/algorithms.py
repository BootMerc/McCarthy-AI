"""Framework-independent estimator catalog and safe constructor boundary (Phase 5)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from importlib import import_module, util
from inspect import signature
from typing import Any, Literal

TaskType = Literal["classification", "regression"]
MatrixFormat = Literal["dense", "sparse"]
ParameterValue = str | int | float | bool | None


class AlgorithmConfigurationError(ValueError):
    """A stable, user-correctable algorithm or estimator configuration failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class ParameterSpec:
    """One explicitly supported user-facing estimator parameter."""

    name: str
    kind: Literal["integer", "number", "boolean", "choice"]
    default: ParameterValue
    description: str
    choices: tuple[ParameterValue, ...] = ()
    minimum: int | float | None = None
    maximum: int | float | None = None
    nullable: bool = False


@dataclass(frozen=True, slots=True)
class SparseRestriction:
    """An option/value pair that is incompatible with sparse feature matrices."""

    parameter: str
    disallowed_values: tuple[ParameterValue, ...]
    message: str


@dataclass(frozen=True, slots=True)
class AlgorithmSpec:
    """Immutable catalog definition for a task-specific estimator."""

    id: str
    display_name: str
    task_type: TaskType
    estimator_module: str
    estimator_class: str
    parameters: tuple[ParameterSpec, ...]
    sparse_supported: bool = True
    sparse_restrictions: tuple[SparseRestriction, ...] = ()
    optional_module: str | None = None
    supports_parallelism: bool = False

    @property
    def available(self) -> bool:
        """Whether this catalog entry's optional runtime dependency is installed."""
        if self.optional_module is None:
            return True
        try:
            return util.find_spec(self.optional_module) is not None
        except (ImportError, ValueError):
            return False

    @property
    def unavailable_reason(self) -> str | None:
        if self.available or self.optional_module is None:
            return None
        return (
            f"Install the optional '{self.optional_module}' dependency to use {self.display_name}."
        )


def _integer(
    name: str,
    default: int,
    description: str,
    *,
    minimum: int,
    maximum: int,
) -> ParameterSpec:
    return ParameterSpec(name, "integer", default, description, minimum=minimum, maximum=maximum)


def _number(
    name: str,
    default: float,
    description: str,
    *,
    minimum: float,
    maximum: float,
) -> ParameterSpec:
    return ParameterSpec(name, "number", default, description, minimum=minimum, maximum=maximum)


def _boolean(name: str, default: bool, description: str) -> ParameterSpec:
    return ParameterSpec(name, "boolean", default, description)


def _choice(
    name: str,
    default: ParameterValue,
    description: str,
    choices: tuple[ParameterValue, ...],
    *,
    nullable: bool = False,
) -> ParameterSpec:
    return ParameterSpec(
        name,
        "choice",
        default,
        description,
        choices=choices,
        nullable=nullable,
    )


def _depth() -> ParameterSpec:
    return ParameterSpec(
        "max_depth",
        "integer",
        None,
        "Maximum tree depth; null allows nodes to expand until another stopping rule applies.",
        minimum=1,
        maximum=1_000,
        nullable=True,
    )


def _tree_split_parameters() -> tuple[ParameterSpec, ...]:
    return (
        _depth(),
        _integer(
            "min_samples_split",
            2,
            "Minimum samples required to split a node.",
            minimum=2,
            maximum=100,
        ),
        _integer(
            "min_samples_leaf", 1, "Minimum samples required at a leaf.", minimum=1, maximum=100
        ),
    )


def _forest_parameters(*, regression: bool) -> tuple[ParameterSpec, ...]:
    criteria: tuple[ParameterValue, ...] = (
        ("squared_error", "absolute_error", "friedman_mse")
        if regression
        else ("gini", "entropy", "log_loss")
    )
    return (
        _integer("n_estimators", 100, "Number of trees in the forest.", minimum=10, maximum=2_000),
        *(
            (_choice("criterion", "squared_error", "Split quality measure.", criteria),)
            if regression
            else (_choice("criterion", "gini", "Split quality measure.", criteria),)
        ),
        *_tree_split_parameters(),
        _choice(
            "max_features",
            "sqrt",
            "Number of features considered at each split.",
            ("sqrt", "log2", None),
        ),
        _boolean("bootstrap", True, "Whether trees are fitted on bootstrap samples."),
    )


_CLASSIFICATION = (
    AlgorithmSpec(
        "logistic_regression",
        "Logistic Regression",
        "classification",
        "sklearn.linear_model",
        "LogisticRegression",
        (
            _number("C", 1.0, "Inverse regularization strength.", minimum=1e-8, maximum=1e6),
            _choice(
                "solver",
                "lbfgs",
                "Optimization algorithm.",
                ("lbfgs", "liblinear", "newton-cg", "newton-cholesky", "sag", "saga"),
            ),
            _integer("max_iter", 1_000, "Maximum solver iterations.", minimum=50, maximum=10_000),
            _choice("class_weight", None, "Optional class balancing.", (None, "balanced")),
        ),
    ),
    AlgorithmSpec(
        "decision_tree_classifier",
        "Decision Tree Classifier",
        "classification",
        "sklearn.tree",
        "DecisionTreeClassifier",
        (
            _choice("criterion", "gini", "Split quality measure.", ("gini", "entropy", "log_loss")),
            *_tree_split_parameters(),
        ),
    ),
    AlgorithmSpec(
        "random_forest_classifier",
        "Random Forest Classifier",
        "classification",
        "sklearn.ensemble",
        "RandomForestClassifier",
        _forest_parameters(regression=False),
        supports_parallelism=True,
    ),
    AlgorithmSpec(
        "gradient_boosting_classifier",
        "Gradient Boosting Classifier",
        "classification",
        "sklearn.ensemble",
        "GradientBoostingClassifier",
        (
            _choice("loss", "log_loss", "Classification loss function.", ("log_loss",)),
            _number(
                "learning_rate",
                0.1,
                "Contribution of each boosting stage.",
                minimum=0.0001,
                maximum=1.0,
            ),
            _integer("n_estimators", 100, "Number of boosting stages.", minimum=10, maximum=2_000),
            _number(
                "subsample",
                1.0,
                "Fraction of samples used for each stage.",
                minimum=0.1,
                maximum=1.0,
            ),
            *_tree_split_parameters(),
        ),
    ),
    AlgorithmSpec(
        "svc",
        "Support Vector Classifier",
        "classification",
        "sklearn.svm",
        "SVC",
        (
            _number("C", 1.0, "Regularization parameter.", minimum=1e-8, maximum=1e6),
            _choice("kernel", "rbf", "Kernel function.", ("linear", "poly", "rbf", "sigmoid")),
            _integer("degree", 3, "Polynomial kernel degree.", minimum=1, maximum=10),
            _choice("gamma", "scale", "Kernel coefficient.", ("scale", "auto")),
        ),
    ),
    AlgorithmSpec(
        "knn_classifier",
        "K-Nearest Neighbors Classifier",
        "classification",
        "sklearn.neighbors",
        "KNeighborsClassifier",
        (
            _integer("n_neighbors", 5, "Number of neighboring samples.", minimum=1, maximum=10_000),
            _choice("weights", "uniform", "Neighbor weighting strategy.", ("uniform", "distance")),
            _choice(
                "algorithm",
                "auto",
                "Neighbor search implementation.",
                ("auto", "ball_tree", "kd_tree", "brute"),
            ),
            _choice(
                "metric",
                "minkowski",
                "Distance metric.",
                ("minkowski", "euclidean", "manhattan", "chebyshev"),
            ),
        ),
        sparse_restrictions=(
            SparseRestriction(
                "algorithm",
                ("kd_tree", "ball_tree"),
                "Sparse KNN input requires algorithm=auto or algorithm=brute.",
            ),
            SparseRestriction(
                "metric", ("chebyshev",), "Sparse KNN input does not support the chebyshev metric."
            ),
        ),
        supports_parallelism=True,
    ),
    AlgorithmSpec(
        "xgboost_classifier",
        "XGBoost Classifier",
        "classification",
        "xgboost",
        "XGBClassifier",
        (
            _integer("n_estimators", 100, "Number of boosting rounds.", minimum=10, maximum=2_000),
            _integer("max_depth", 6, "Maximum tree depth.", minimum=1, maximum=30),
            _number("learning_rate", 0.3, "Boosting learning rate.", minimum=0.0001, maximum=1.0),
            _number(
                "subsample",
                0.8,
                "Fraction of samples used per boosting round.",
                minimum=0.1,
                maximum=1.0,
            ),
            _number(
                "colsample_bytree",
                0.8,
                "Fraction of features sampled per tree.",
                minimum=0.1,
                maximum=1.0,
            ),
            _number("reg_lambda", 1.0, "L2 regularization strength.", minimum=0.0, maximum=1_000.0),
        ),
        optional_module="xgboost",
        supports_parallelism=True,
    ),
)

_REGRESSION = (
    AlgorithmSpec(
        "linear_regression",
        "Linear Regression",
        "regression",
        "sklearn.linear_model",
        "LinearRegression",
        (
            _boolean("fit_intercept", True, "Whether to calculate an intercept."),
            _boolean("positive", False, "Whether coefficients must be positive."),
        ),
        sparse_restrictions=(
            SparseRestriction(
                "positive",
                (True,),
                "Sparse Linear Regression input does not support positive=true.",
            ),
        ),
    ),
    AlgorithmSpec(
        "ridge_regression",
        "Ridge Regression",
        "regression",
        "sklearn.linear_model",
        "Ridge",
        (
            _number("alpha", 1.0, "L2 regularization strength.", minimum=0.0, maximum=1e6),
            _boolean("fit_intercept", True, "Whether to calculate an intercept."),
            _choice(
                "solver",
                "auto",
                "Numerical solver.",
                ("auto", "svd", "cholesky", "lsqr", "sparse_cg", "sag", "saga"),
            ),
        ),
        sparse_restrictions=(
            SparseRestriction(
                "solver",
                ("svd", "cholesky", "saga"),
                "Sparse Ridge input does not support the selected solver.",
            ),
        ),
    ),
    AlgorithmSpec(
        "lasso_regression",
        "Lasso Regression",
        "regression",
        "sklearn.linear_model",
        "Lasso",
        (
            _number("alpha", 1.0, "L1 regularization strength.", minimum=0.0, maximum=1e6),
            _boolean("fit_intercept", True, "Whether to calculate an intercept."),
            _integer(
                "max_iter",
                10_000,
                "Maximum coordinate-descent iterations.",
                minimum=100,
                maximum=100_000,
            ),
        ),
    ),
    AlgorithmSpec(
        "decision_tree_regressor",
        "Decision Tree Regressor",
        "regression",
        "sklearn.tree",
        "DecisionTreeRegressor",
        (
            _choice(
                "criterion",
                "squared_error",
                "Split quality measure.",
                ("squared_error", "friedman_mse", "absolute_error"),
            ),
            *_tree_split_parameters(),
        ),
    ),
    AlgorithmSpec(
        "random_forest_regressor",
        "Random Forest Regressor",
        "regression",
        "sklearn.ensemble",
        "RandomForestRegressor",
        _forest_parameters(regression=True),
        supports_parallelism=True,
    ),
    AlgorithmSpec(
        "gradient_boosting_regressor",
        "Gradient Boosting Regressor",
        "regression",
        "sklearn.ensemble",
        "GradientBoostingRegressor",
        (
            _choice(
                "loss",
                "squared_error",
                "Regression loss function.",
                ("squared_error", "absolute_error", "huber", "quantile"),
            ),
            _number(
                "learning_rate",
                0.1,
                "Contribution of each boosting stage.",
                minimum=0.0001,
                maximum=1.0,
            ),
            _integer("n_estimators", 100, "Number of boosting stages.", minimum=10, maximum=2_000),
            _number(
                "subsample",
                1.0,
                "Fraction of samples used for each stage.",
                minimum=0.1,
                maximum=1.0,
            ),
            *_tree_split_parameters(),
        ),
    ),
    AlgorithmSpec(
        "xgboost_regressor",
        "XGBoost Regressor",
        "regression",
        "xgboost",
        "XGBRegressor",
        (
            _integer("n_estimators", 100, "Number of boosting rounds.", minimum=10, maximum=2_000),
            _integer("max_depth", 6, "Maximum tree depth.", minimum=1, maximum=30),
            _number("learning_rate", 0.3, "Boosting learning rate.", minimum=0.0001, maximum=1.0),
            _number(
                "subsample",
                0.8,
                "Fraction of samples used per boosting round.",
                minimum=0.1,
                maximum=1.0,
            ),
            _number(
                "colsample_bytree",
                0.8,
                "Fraction of features sampled per tree.",
                minimum=0.1,
                maximum=1.0,
            ),
            _number("reg_lambda", 1.0, "L2 regularization strength.", minimum=0.0, maximum=1_000.0),
        ),
        optional_module="xgboost",
        supports_parallelism=True,
    ),
)

_CATALOG = (*_CLASSIFICATION, *_REGRESSION)
_BY_ID = {item.id: item for item in _CATALOG}


def get_algorithm_catalog(task_type: TaskType | None = None) -> tuple[AlgorithmSpec, ...]:
    """Return the complete immutable catalog, optionally filtered by task type."""
    if task_type is not None and task_type not in {"classification", "regression"}:
        raise ValueError(f"Unsupported task type: {task_type!r}")
    if task_type is None:
        return _CATALOG
    return tuple(item for item in _CATALOG if item.task_type == task_type)


def get_algorithm_spec(algorithm_id: str) -> AlgorithmSpec:
    """Resolve a stable algorithm ID or raise a typed configuration error."""
    try:
        return _BY_ID[algorithm_id]
    except KeyError as exc:
        raise AlgorithmConfigurationError(
            "unknown_algorithm", f"Unknown algorithm ID: {algorithm_id}."
        ) from exc


def _validate_parameter(spec: ParameterSpec, value: object) -> None:
    if value is None and (spec.nullable or (spec.kind == "choice" and None in spec.choices)):
        return
    if value is None:
        raise AlgorithmConfigurationError("invalid_parameter", f"{spec.name} cannot be null.")

    if spec.kind == "integer":
        valid_type = type(value) is int
    elif spec.kind == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            valid_type = False
        else:
            try:
                valid_type = math.isfinite(float(value))
            except OverflowError:
                valid_type = False
    elif spec.kind == "boolean":
        valid_type = type(value) is bool
    else:
        valid_type = any(type(value) is type(choice) and value == choice for choice in spec.choices)
    if not valid_type:
        if spec.kind == "choice":
            expected = ", ".join(repr(choice) for choice in spec.choices)
            message = f"{spec.name} must be one of: {expected}."
        else:
            message = f"{spec.name} must be a {spec.kind} value."
        raise AlgorithmConfigurationError("invalid_parameter", message)

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if spec.minimum is not None and value < spec.minimum:
            raise AlgorithmConfigurationError(
                "invalid_parameter", f"{spec.name} must be at least {spec.minimum}."
            )
        if spec.maximum is not None and value > spec.maximum:
            raise AlgorithmConfigurationError(
                "invalid_parameter", f"{spec.name} must be at most {spec.maximum}."
            )


def validate_algorithm_configuration(
    algorithm_id: str,
    task_type: TaskType,
    parameters: dict[str, object] | None = None,
    *,
    matrix_format: MatrixFormat = "dense",
) -> AlgorithmSpec:
    """Validate a user configuration against the catalog and matrix contract."""
    spec = get_algorithm_spec(algorithm_id)
    if task_type not in {"classification", "regression"} or task_type != spec.task_type:
        raise AlgorithmConfigurationError(
            "task_type_mismatch",
            f"{spec.display_name} supports {spec.task_type}, not {task_type}.",
        )
    if matrix_format not in {"dense", "sparse"}:
        raise AlgorithmConfigurationError(
            "invalid_matrix_format", "matrix_format must be 'dense' or 'sparse'."
        )
    if not spec.available:
        raise AlgorithmConfigurationError(
            "algorithm_unavailable",
            spec.unavailable_reason or "Algorithm dependency is unavailable.",
        )

    supplied = parameters or {}
    known = {parameter.name: parameter for parameter in spec.parameters}
    unknown = sorted(set(supplied) - set(known))
    if unknown:
        raise AlgorithmConfigurationError(
            "unknown_parameter",
            f"Unsupported parameters for {spec.display_name}: {', '.join(unknown)}.",
        )
    for name, value in supplied.items():
        _validate_parameter(known[name], value)

    if matrix_format == "sparse":
        if not spec.sparse_supported:
            raise AlgorithmConfigurationError(
                "incompatible_matrix_format", f"{spec.display_name} does not support sparse input."
            )
        for restriction in spec.sparse_restrictions:
            value = supplied.get(restriction.parameter, known[restriction.parameter].default)
            if any(
                type(value) is type(blocked) and value == blocked
                for blocked in restriction.disallowed_values
            ):
                raise AlgorithmConfigurationError("incompatible_matrix_format", restriction.message)
    return spec


def build_estimator(
    algorithm_id: str,
    task_type: TaskType,
    parameters: dict[str, object] | None = None,
    *,
    matrix_format: MatrixFormat = "dense",
    random_state: int = 42,
    n_jobs: int = 1,
) -> Any:
    """Build an allowlisted estimator, injecting runtime randomness and parallelism."""
    if type(random_state) is not int or not 0 <= random_state <= 2**32 - 1:
        raise AlgorithmConfigurationError(
            "invalid_random_state", "random_state must be an integer between 0 and 4294967295."
        )
    if type(n_jobs) is not int or n_jobs < 1:
        raise AlgorithmConfigurationError("invalid_n_jobs", "n_jobs must be a positive integer.")

    spec = validate_algorithm_configuration(
        algorithm_id, task_type, parameters, matrix_format=matrix_format
    )
    values: dict[str, object] = {parameter.name: parameter.default for parameter in spec.parameters}
    values.update(parameters or {})
    estimator_type = getattr(import_module(spec.estimator_module), spec.estimator_class)
    supported_runtime_arguments = signature(estimator_type).parameters
    if "random_state" in supported_runtime_arguments:
        values["random_state"] = random_state
    if spec.supports_parallelism and "n_jobs" in supported_runtime_arguments:
        values["n_jobs"] = n_jobs
    return estimator_type(**values)


__all__ = [
    "AlgorithmConfigurationError",
    "AlgorithmSpec",
    "MatrixFormat",
    "ParameterSpec",
    "TaskType",
    "build_estimator",
    "get_algorithm_catalog",
    "get_algorithm_spec",
    "validate_algorithm_configuration",
]

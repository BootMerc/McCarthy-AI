"""Tests for the Phase 5 algorithm catalog and estimator construction boundary."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from mccarthy_ml.algorithms import (
    AlgorithmConfigurationError,
    build_estimator,
    get_algorithm_catalog,
    validate_algorithm_configuration,
)


def _training_data() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    features = np.asarray(
        [[index % 7, index % 3, (index * 2) % 5] for index in range(48)],
        dtype=np.float64,
    )
    classification_target = np.asarray([index % 2 for index in range(48)], dtype=np.int64)
    regression_target = features[:, 0] * 1.5 + features[:, 1] * 0.7 + 2.0
    return features, classification_target, regression_target


def test_catalog_contains_fourteen_unique_task_specific_estimators() -> None:
    catalog = get_algorithm_catalog()

    assert len(catalog) == 14
    assert len({item.id for item in catalog}) == 14
    assert len(get_algorithm_catalog("classification")) == 7
    assert len(get_algorithm_catalog("regression")) == 7
    assert {item.task_type for item in catalog} == {"classification", "regression"}


def test_xgboost_availability_is_detected_without_importing_it() -> None:
    entries = [item for item in get_algorithm_catalog() if item.id.startswith("xgboost_")]

    assert len(entries) == 2
    assert all(item.optional_module == "xgboost" for item in entries)
    for item in entries:
        if item.available:
            assert item.unavailable_reason is None
        else:
            assert "Install the optional 'xgboost'" in (item.unavailable_reason or "")
            with pytest.raises(AlgorithmConfigurationError) as caught:
                build_estimator(item.id, item.task_type)
            assert caught.value.code == "algorithm_unavailable"


@pytest.mark.parametrize(
    ("algorithm_id", "task_type"),
    [(item.id, item.task_type) for item in get_algorithm_catalog() if item.available],
)
def test_every_installed_estimator_fits_dense_and_sparse_inputs(
    algorithm_id: str,
    task_type: str,
) -> None:
    features, classification_target, regression_target = _training_data()
    target = classification_target if task_type == "classification" else regression_target
    spec = next(item for item in get_algorithm_catalog() if item.id == algorithm_id)
    parameters: dict[str, object] = {}
    if any(parameter.name == "n_estimators" for parameter in spec.parameters):
        parameters["n_estimators"] = 10

    dense_estimator = build_estimator(
        algorithm_id,
        task_type,
        parameters,
        matrix_format="dense",
        random_state=17,
        n_jobs=1,  # type: ignore[arg-type]
    )
    dense_estimator.fit(features, target)
    assert len(dense_estimator.predict(features)) == len(target)

    sparse_estimator = build_estimator(
        algorithm_id,
        task_type,
        parameters,
        matrix_format="sparse",
        random_state=17,
        n_jobs=1,  # type: ignore[arg-type]
    )
    sparse_features = csr_matrix(features)
    sparse_estimator.fit(sparse_features, target)
    assert len(sparse_estimator.predict(sparse_features)) == len(target)


def test_catalog_defaults_construct_estimators_with_trusted_runtime_values() -> None:
    estimator = build_estimator(
        "random_forest_classifier",
        "classification",
        {"n_estimators": 10},
        random_state=23,
        n_jobs=1,
    )

    assert estimator.get_params()["random_state"] == 23
    assert estimator.get_params()["n_jobs"] == 1


def test_nullable_choice_parameters_accept_explicit_null_values() -> None:
    validate_algorithm_configuration(
        "logistic_regression", "classification", {"class_weight": None}
    )
    validate_algorithm_configuration(
        "random_forest_classifier", "classification", {"max_features": None}
    )


def test_data_dependent_loss_options_are_not_advertised_without_target_guards() -> None:
    gradient_boosting = next(
        item for item in get_algorithm_catalog() if item.id == "gradient_boosting_classifier"
    )
    random_forest = next(
        item for item in get_algorithm_catalog() if item.id == "random_forest_regressor"
    )
    decision_tree = next(
        item for item in get_algorithm_catalog() if item.id == "decision_tree_regressor"
    )

    assert gradient_boosting.parameters[0].choices == ("log_loss",)
    for estimator in (random_forest, decision_tree):
        criterion = next(item for item in estimator.parameters if item.name == "criterion")
        assert "poisson" not in criterion.choices


def test_random_forest_is_reproducible_with_the_same_runtime_seed() -> None:
    features, target, _ = _training_data()
    first = build_estimator(
        "random_forest_classifier", "classification", {"n_estimators": 20}, random_state=31
    )
    second = build_estimator(
        "random_forest_classifier", "classification", {"n_estimators": 20}, random_state=31
    )

    first.fit(features, target)
    second.fit(features, target)

    np.testing.assert_array_equal(first.predict(features), second.predict(features))


def test_wrong_task_is_rejected() -> None:
    with pytest.raises(AlgorithmConfigurationError) as caught:
        validate_algorithm_configuration("linear_regression", "classification")  # type: ignore[arg-type]

    assert caught.value.code == "task_type_mismatch"


def test_unknown_algorithm_and_user_parameter_are_rejected() -> None:
    with pytest.raises(AlgorithmConfigurationError) as unknown:
        validate_algorithm_configuration("not_a_model", "classification")
    assert unknown.value.code == "unknown_algorithm"

    with pytest.raises(AlgorithmConfigurationError) as parameter:
        validate_algorithm_configuration(
            "decision_tree_classifier", "classification", {"arbitrary_constructor_kwarg": 1}
        )
    assert parameter.value.code == "unknown_parameter"


@pytest.mark.parametrize(
    "parameters",
    [
        {"max_depth": True},
        {"max_depth": 0},
        {"criterion": "not-a-criterion"},
        {"min_samples_leaf": 101},
        {"max_depth": 10**1000},
    ],
)
def test_invalid_parameter_types_choices_and_ranges_are_rejected(
    parameters: dict[str, object],
) -> None:
    with pytest.raises(AlgorithmConfigurationError) as caught:
        validate_algorithm_configuration("decision_tree_classifier", "classification", parameters)

    assert caught.value.code == "invalid_parameter"


@pytest.mark.parametrize(
    ("algorithm_id", "parameters"),
    [
        ("knn_classifier", {"algorithm": "kd_tree"}),
        ("knn_classifier", {"metric": "chebyshev"}),
        ("linear_regression", {"positive": True}),
        ("ridge_regression", {"solver": "svd"}),
        ("ridge_regression", {"solver": "cholesky"}),
        ("ridge_regression", {"solver": "saga"}),
    ],
)
def test_adr_0005_sparse_incompatibilities_are_rejected(
    algorithm_id: str,
    parameters: dict[str, object],
) -> None:
    with pytest.raises(AlgorithmConfigurationError) as caught:
        validate_algorithm_configuration(
            algorithm_id,
            "classification" if algorithm_id == "knn_classifier" else "regression",
            parameters,
            matrix_format="sparse",
        )

    assert caught.value.code == "incompatible_matrix_format"


def test_runtime_seed_and_parallelism_cannot_be_supplied_as_model_options() -> None:
    with pytest.raises(AlgorithmConfigurationError) as seed:
        build_estimator("decision_tree_classifier", "classification", {"random_state": 9})
    assert seed.value.code == "unknown_parameter"

    with pytest.raises(AlgorithmConfigurationError) as parallelism:
        build_estimator("random_forest_classifier", "classification", {"n_jobs": 8})
    assert parallelism.value.code == "unknown_parameter"


def test_invalid_runtime_seed_and_parallelism_are_rejected() -> None:
    with pytest.raises(AlgorithmConfigurationError) as seed:
        build_estimator("decision_tree_classifier", "classification", random_state=-1)
    assert seed.value.code == "invalid_random_state"

    with pytest.raises(AlgorithmConfigurationError) as parallelism:
        build_estimator("decision_tree_classifier", "classification", n_jobs=0)
    assert parallelism.value.code == "invalid_n_jobs"

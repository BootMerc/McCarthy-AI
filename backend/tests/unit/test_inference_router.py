"""Strict one-record input and request-authentication contracts for inference routes."""

from __future__ import annotations

from typing import cast
from uuid import uuid4

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from sklearn.base import BaseEstimator  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import FunctionTransformer  # type: ignore[import-untyped]

from mccarthy_api.accounts.dependencies import _is_public_inference_request
from mccarthy_api.deployments.inference_router import (
    _bearer_token,
    _prediction_frame,
    _preflight_frame,
)
from mccarthy_api.deployments.inference_runtime import (
    InferenceRuntimeError,
    InputFeature,
    LoadedArtifact,
    _run_prediction,
)


def _loaded(features: tuple[InputFeature, ...]) -> LoadedArtifact:
    return LoadedArtifact(
        model_version_id=uuid4(),
        artifact_sha256="a" * 64,
        pipeline=cast(Pipeline, object()),
        input_features=features,
        artifact_size_bytes=128,
        estimated_memory_bytes=384,
    )


def test_public_inference_security_bypass_matches_only_the_versioned_uuid_route() -> None:
    deployment_id = uuid4()
    assert _is_public_inference_request("POST", f"/v1/deployments/{deployment_id}/predict")
    assert not _is_public_inference_request("GET", f"/v1/deployments/{deployment_id}/predict")
    assert not _is_public_inference_request("POST", "/v1/deployments/not-a-uuid/predict")
    assert not _is_public_inference_request("POST", f"/v1/deployments/{deployment_id}/activate")
    assert not _is_public_inference_request("POST", "/v1/deployments/predict")


def test_bearer_authentication_requires_one_nonempty_token() -> None:
    assert _bearer_token("Bearer mk_abc") == "mk_abc"
    assert _bearer_token("bearer mk_abc") == "mk_abc"
    for authorization in (None, "", "Basic abc", "Bearer", "Bearer  ", "Bearer a b"):
        with pytest.raises(HTTPException) as caught:
            _bearer_token(authorization)
        assert caught.value.status_code == 401


def test_prediction_frame_preserves_schema_order_and_normalizes_nulls() -> None:
    loaded = _loaded((InputFeature("amount", "numeric"), InputFeature("region", "categorical")))

    frame = _prediction_frame({"region": None, "amount": 12}, loaded, maximum_string_length=256)

    assert list(frame.columns) == ["amount", "region"]
    assert frame.iloc[0]["amount"] == 12.0
    assert pd.isna(frame.iloc[0]["region"])


@pytest.mark.parametrize(
    "payload",
    [
        {"amount": 1},
        {"amount": 1, "region": "north", "unexpected": "x"},
    ],
)
def test_prediction_rejects_missing_and_unknown_features(payload: dict[str, object]) -> None:
    loaded = _loaded((InputFeature("amount", "numeric"), InputFeature("region", "categorical")))
    with pytest.raises(InferenceRuntimeError) as caught:
        _prediction_frame(payload, loaded, maximum_string_length=256)
    assert caught.value.code == "prediction_features_invalid"
    assert caught.value.status_code == 422


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"amount": True, "region": "north"}, "prediction_feature_type_invalid"),
        ({"amount": "12", "region": "north"}, "prediction_feature_type_invalid"),
        ({"amount": float("inf"), "region": "north"}, "prediction_feature_type_invalid"),
        ({"amount": 12, "region": 99}, "prediction_feature_type_invalid"),
        ({"amount": 12, "region": ["north"]}, "prediction_value_unsupported"),
    ],
)
def test_prediction_rejects_unsupported_or_mistyped_feature_values(
    payload: dict[str, object], code: str
) -> None:
    loaded = _loaded((InputFeature("amount", "numeric"), InputFeature("region", "categorical")))
    with pytest.raises(InferenceRuntimeError) as caught:
        _prediction_frame(payload, loaded, maximum_string_length=256)
    assert caught.value.code == code
    assert caught.value.status_code == 422


def test_prediction_rejects_overlong_feature_names_and_values() -> None:
    loaded = _loaded((InputFeature("amount", "numeric"),))
    with pytest.raises(InferenceRuntimeError) as caught:
        _prediction_frame({"amount": "x" * 257}, loaded, maximum_string_length=256)
    assert caught.value.code == "prediction_string_too_long"


def test_activation_self_check_uses_schema_derived_values_without_dataset_rows() -> None:
    loaded = _loaded((InputFeature("amount", "numeric"), InputFeature("region", "categorical")))
    frame = _preflight_frame(loaded)
    assert frame.to_dict(orient="records") == [
        {"amount": 0.0, "region": "__mccarthy_activation_check__"}
    ]


class _ProbabilityEstimator(BaseEstimator):
    def fit(self, _features: object, _target: object = None) -> _ProbabilityEstimator:
        self.classes_ = np.asarray(["no", "yes"])
        return self

    def predict(self, _features: object) -> np.ndarray:
        return np.asarray(["yes"])

    def predict_proba(self, _features: object) -> np.ndarray:
        return np.asarray([[0.2, 0.8]])


def test_bounded_prediction_helper_returns_finite_probability_scores() -> None:
    pipeline = Pipeline(
        [
            ("identity", FunctionTransformer(validate=False)),
            ("estimator", _ProbabilityEstimator()),
        ]
    )
    pipeline.named_steps["estimator"].fit(pd.DataFrame({"amount": [1]}))

    result = _run_prediction(pipeline, pd.DataFrame({"amount": [2.0]}))

    assert result.prediction == "yes"
    assert result.score_type == "probability"
    assert result.scores == (
        {"label": "no", "score": 0.2},
        {"label": "yes", "score": 0.8},
    )


class _NonFiniteEstimator(BaseEstimator):
    def fit(self, _features: object, _target: object = None) -> _NonFiniteEstimator:
        return self

    def predict(self, _features: object) -> np.ndarray:
        return np.asarray([np.inf])


def test_prediction_helper_rejects_non_finite_model_output() -> None:
    pipeline = Pipeline(
        [
            ("identity", FunctionTransformer(validate=False)),
            ("estimator", _NonFiniteEstimator()),
        ]
    )
    pipeline.named_steps["estimator"].fit(pd.DataFrame({"amount": [1]}))

    with pytest.raises(InferenceRuntimeError) as caught:
        _run_prediction(pipeline, pd.DataFrame({"amount": [2.0]}))
    assert caught.value.code == "prediction_output_invalid"
    assert caught.value.status_code == 502

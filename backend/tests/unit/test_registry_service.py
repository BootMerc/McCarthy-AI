"""Registry validation and safe evaluation-snapshot behavior."""

from __future__ import annotations

import math

import pytest

from mccarthy_api.registry.service import (
    RegistryError,
    _evaluation_snapshot,
    _normalise_description,
    _normalise_name,
)


def test_model_names_and_descriptions_are_trimmed_and_bounded() -> None:
    assert _normalise_name("  Customer conversion  ") == "Customer conversion"
    assert _normalise_description("  release candidate  ") == "release candidate"
    assert _normalise_description("   ") is None
    assert _normalise_description(None) is None


@pytest.mark.parametrize("name", ["", "  ", "x" * 121, "bad\nname", "bad\x7fname"])
def test_invalid_model_names_are_rejected(name: str) -> None:
    with pytest.raises(RegistryError) as caught:
        _normalise_name(name)

    assert caught.value.status_code == 422
    assert caught.value.code == "invalid_model_name"


def test_model_description_length_is_bounded() -> None:
    with pytest.raises(RegistryError) as caught:
        _normalise_description("x" * 2001)

    assert caught.value.code == "invalid_model_description"


def test_evaluation_snapshot_keeps_only_partition_rows_and_finite_metrics() -> None:
    snapshot = _evaluation_snapshot(
        {
            "partitions": {
                "train": {
                    "rows": 80,
                    "metrics": {
                        "accuracy": 0.9,
                        "rmse": 1.2,
                        "nan_metric": math.nan,
                        "infinite_metric": math.inf,
                        "invalid_metric": "0.5",
                    },
                    "curves": {"roc": [{"threshold": 0.5}]},
                },
                "test": {"rows": 20, "metrics": {"accuracy": 0.85}},
                "validation": None,
                "ignored": {"rows": 999, "metrics": {"leak": 1.0}},
            }
        }
    )

    assert snapshot == {
        "partitions": {
            "train": {"rows": 80, "metrics": {"accuracy": 0.9, "rmse": 1.2}},
            "test": {"rows": 20, "metrics": {"accuracy": 0.85}},
        }
    }

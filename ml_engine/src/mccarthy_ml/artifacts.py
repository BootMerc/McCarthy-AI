"""Safe, version-pinned model artifacts using skops only (ADR-0004)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
import skops.io as sio  # type: ignore[import-untyped]
from scipy.sparse import csr_matrix  # type: ignore[import-untyped]
from sklearn.compose import ColumnTransformer  # type: ignore[import-untyped]
from sklearn.impute import SimpleImputer  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, OrdinalEncoder  # type: ignore[import-untyped]

from mccarthy_ml.algorithms import get_algorithm_spec

ArtifactTask = Literal["classification", "regression"]
ArtifactMatrix = Literal["dense", "sparse"]
_SCHEMA_VERSION = 1

# Code-owned trust list. Never extend it using values read from an artifact.
TRUSTED_TYPES = frozenset(
    {
        "numpy.dtype",
        "sklearn.tree._tree.Tree",
        "sklearn.neighbors._kd_tree.KDTree",
        "sklearn.neighbors._ball_tree.BallTree",
        "sklearn.metrics._dist_metrics.EuclideanDistance64",
        "sklearn.metrics._dist_metrics.ManhattanDistance64",
        "sklearn.metrics._dist_metrics.ChebyshevDistance64",
        "xgboost.core.Booster",
        "xgboost.sklearn.XGBClassifier",
        "xgboost.sklearn.XGBRegressor",
        "scipy.sparse._csr.csr_matrix",
    }
)


class ModelArtifactError(ValueError):
    """Stable, actionable artifact validation or compatibility failure."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class ArtifactManifest:
    schema_version: int
    format: str
    algorithm_id: str
    task_type: str
    matrix_format: str
    feature_names: tuple[str, ...]
    artifact_size: int
    sha256: str
    library_versions: dict[str, str]
    trusted_types: tuple[str, ...]
    pipeline_steps: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["feature_names"] = list(self.feature_names)
        value["trusted_types"] = list(self.trusted_types)
        value["pipeline_steps"] = list(self.pipeline_steps)
        return value


def _library_versions() -> dict[str, str]:
    result: dict[str, str] = {}
    for package in ("numpy", "scipy", "scikit-learn", "skops", "xgboost"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            if package != "xgboost":
                raise ModelArtifactError(
                    "artifact_environment_invalid", f"Required package {package} is not installed."
                ) from None
            result[package] = "not-installed"
    return result


def _validate_pipeline(pipeline: object, algorithm_id: str, matrix_format: ArtifactMatrix) -> None:
    if not isinstance(pipeline, Pipeline):
        raise ModelArtifactError(
            "artifact_invalid_structure", "Artifact root must be a scikit-learn Pipeline."
        )
    if type(pipeline) is not Pipeline:
        raise ModelArtifactError(
            "artifact_invalid_structure", "Pipeline subclasses are not approved for loading."
        )
    spec = get_algorithm_spec(algorithm_id)
    expected_steps = [
        "preprocessor",
        *(["ensure_sparse"] if matrix_format == "sparse" else []),
        "estimator",
    ]
    if [name for name, _ in pipeline.steps] != expected_steps:
        raise ModelArtifactError(
            "artifact_invalid_structure",
            "Pipeline steps do not match the approved preprocessing contract.",
        )
    if pipeline.memory is not None or pipeline.verbose is not False:
        raise ModelArtifactError(
            "artifact_invalid_structure", "Pipeline caching and verbosity are not approved."
        )
    preprocessor = pipeline.named_steps["preprocessor"]
    estimator = pipeline.named_steps["estimator"]
    if not isinstance(preprocessor, ColumnTransformer):
        raise ModelArtifactError(
            "artifact_invalid_structure", "Preprocessing must use ColumnTransformer."
        )
    if type(preprocessor) is not ColumnTransformer:
        raise ModelArtifactError(
            "artifact_invalid_structure", "ColumnTransformer subclasses are not approved."
        )
    if (
        preprocessor.remainder != "drop"
        or preprocessor.n_jobs is not None
        or preprocessor.transformer_weights is not None
        or preprocessor.sparse_threshold != (1.0 if matrix_format == "sparse" else 0.0)
        or preprocessor.verbose_feature_names_out is not True
    ):
        raise ModelArtifactError(
            "artifact_invalid_structure",
            "ColumnTransformer settings do not match the approved contract.",
        )
    expected_estimator = getattr(import_module(spec.estimator_module), spec.estimator_class)
    if type(estimator) is not expected_estimator:
        raise ModelArtifactError(
            "artifact_algorithm_mismatch", "Estimator class does not match the algorithm catalog."
        )
    if matrix_format == "sparse" and not isinstance(
        pipeline.named_steps["ensure_sparse"], FunctionTransformer
    ):
        raise ModelArtifactError(
            "artifact_invalid_structure",
            "Sparse artifacts require the approved sparse-output step.",
        )
    if (
        matrix_format == "sparse"
        and type(pipeline.named_steps["ensure_sparse"]) is not FunctionTransformer
    ):
        raise ModelArtifactError(
            "artifact_invalid_structure", "FunctionTransformer subclasses are not approved."
        )
    if matrix_format == "sparse":
        sparse_step = pipeline.named_steps["ensure_sparse"]
        if (
            sparse_step.func is not csr_matrix
            or sparse_step.inverse_func is not None
            or sparse_step.kw_args is not None
            or sparse_step.inv_kw_args is not None
            or sparse_step.accept_sparse is not True
            or sparse_step.feature_names_out != "one-to-one"
        ):
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "Sparse conversion function or settings are not approved.",
            )
    if matrix_format == "dense" and "ensure_sparse" in pipeline.named_steps:
        raise ModelArtifactError(
            "artifact_invalid_structure", "Dense artifacts cannot contain a sparse-output step."
        )
    seen_features: set[str] = set()
    for feature_name, transformer, columns in preprocessor.transformers_:
        if (
            not isinstance(feature_name, str)
            or not isinstance(columns, list)
            or columns != [feature_name]
            or feature_name in seen_features
        ):
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "Each preprocessing branch must select one unique named feature.",
            )
        seen_features.add(feature_name)
        if not isinstance(transformer, Pipeline):
            raise ModelArtifactError(
                "artifact_invalid_structure", "Each feature transform must be an approved Pipeline."
            )
        if type(transformer) is not Pipeline:
            raise ModelArtifactError(
                "artifact_invalid_structure", "Feature pipeline subclasses are not approved."
            )
        if transformer.memory is not None or transformer.verbose is not False:
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "Feature pipeline caching and verbosity are not approved.",
            )
        if [name for name, _ in transformer.steps] not in (["imputer"], ["imputer", "encoder"]):
            raise ModelArtifactError(
                "artifact_invalid_structure", "Feature transform contains unapproved steps."
            )
        if not isinstance(transformer.named_steps["imputer"], SimpleImputer):
            raise ModelArtifactError(
                "artifact_invalid_structure", "Feature imputation must use SimpleImputer."
            )
        if type(transformer.named_steps["imputer"]) is not SimpleImputer:
            raise ModelArtifactError(
                "artifact_invalid_structure", "SimpleImputer subclasses are not approved."
            )
        imputer = transformer.named_steps["imputer"]
        if (
            imputer.strategy
            not in (
                {"mean", "median", "constant"}
                if "encoder" not in transformer.named_steps
                else {"most_frequent", "constant"}
            )
            or imputer.add_indicator is not False
            or imputer.keep_empty_features is not True
            or imputer.copy is not True
            or not isinstance(imputer.missing_values, (float, int))
            or not np.isnan(imputer.missing_values)
        ):
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "SimpleImputer settings are outside the supported contract.",
            )
        if "encoder" in transformer.named_steps and not isinstance(
            transformer.named_steps["encoder"], (OneHotEncoder, OrdinalEncoder)
        ):
            raise ModelArtifactError(
                "artifact_invalid_structure", "Only one-hot and ordinal encoders are approved."
            )
        if "encoder" in transformer.named_steps and type(
            transformer.named_steps["encoder"]
        ) not in (OneHotEncoder, OrdinalEncoder):
            raise ModelArtifactError(
                "artifact_invalid_structure", "Encoder subclasses are not approved."
            )
        if "encoder" in transformer.named_steps:
            encoder = transformer.named_steps["encoder"]
            if type(encoder) is OneHotEncoder:
                if (
                    encoder.handle_unknown != "ignore"
                    or not isinstance(encoder.categories, str)
                    or encoder.categories != "auto"
                    or encoder.sparse_output != (matrix_format == "sparse")
                    or encoder.drop is not None
                    or encoder.min_frequency is not None
                    or encoder.max_categories is not None
                    or encoder.dtype is not np.float64
                    or encoder.feature_name_combiner != "concat"
                ):
                    raise ModelArtifactError(
                        "artifact_invalid_structure",
                        "OneHotEncoder settings are outside the supported contract.",
                    )
            elif (
                matrix_format != "dense"
                or encoder.handle_unknown != "use_encoded_value"
                or encoder.unknown_value != -1
                or not isinstance(encoder.encoded_missing_value, (float, int))
                or not np.isnan(encoder.encoded_missing_value)
                or encoder.dtype is not np.float64
                or encoder.min_frequency is not None
                or encoder.max_categories is not None
            ):
                raise ModelArtifactError(
                    "artifact_invalid_structure",
                    "OrdinalEncoder settings are outside the supported contract.",
                )


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _write_manifest(path: Path, payload: dict[str, object]) -> None:
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = stream.name
            json.dump(payload, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def save_model_artifact(
    pipeline: Pipeline,
    artifact_path: str | Path,
    *,
    algorithm_id: str,
    task_type: ArtifactTask,
    matrix_format: ArtifactMatrix,
    feature_names: tuple[str, ...],
    verification_features: pd.DataFrame,
) -> ArtifactManifest:
    """Dump, inspect, reload and prediction-check before publishing the artifact."""
    spec = get_algorithm_spec(algorithm_id)
    if spec.task_type != task_type:
        raise ModelArtifactError(
            "artifact_algorithm_mismatch", "Task type does not match the algorithm catalog."
        )
    if matrix_format not in {"dense", "sparse"} or not feature_names or verification_features.empty:
        raise ModelArtifactError(
            "artifact_invalid_input",
            "Valid metadata and a non-empty verification sample are required.",
        )
    _validate_pipeline(pipeline, algorithm_id, matrix_format)
    fitted_names = tuple(
        str(item) for item in pipeline.named_steps["preprocessor"].get_feature_names_out()
    )
    if fitted_names != feature_names:
        raise ModelArtifactError(
            "artifact_feature_mismatch", "Feature names do not match the fitted preprocessor."
        )

    destination = Path(artifact_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".skops", dir=destination.parent, delete=False
        ) as stream:
            temporary = stream.name
        sio.dump(pipeline, temporary)
        discovered = set(sio.get_untrusted_types(file=temporary))
        unsupported = sorted(discovered - TRUSTED_TYPES)
        if unsupported:
            raise ModelArtifactError(
                "artifact_unsupported_type",
                "Unsupported untrusted types: " + ", ".join(unsupported),
            )
        restored = sio.load(temporary, trusted=sorted(TRUSTED_TYPES))
        _validate_pipeline(restored, algorithm_id, matrix_format)
        expected = np.asarray(pipeline.predict(verification_features))
        actual = np.asarray(restored.predict(verification_features))
        if expected.shape != actual.shape or not np.array_equal(expected, actual):
            raise ModelArtifactError(
                "artifact_roundtrip_mismatch", "Predictions changed after serialization."
            )
        os.replace(temporary, destination)
        temporary = None
    except ModelArtifactError:
        raise
    except Exception as exc:
        raise ModelArtifactError(
            "artifact_save_failed", f"Safe skops save failed: {str(exc).splitlines()[0]}"
        ) from exc
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)

    manifest = ArtifactManifest(
        schema_version=_SCHEMA_VERSION,
        format="skops",
        algorithm_id=algorithm_id,
        task_type=task_type,
        matrix_format=matrix_format,
        feature_names=feature_names,
        artifact_size=destination.stat().st_size,
        sha256=_digest(destination),
        library_versions=_library_versions(),
        trusted_types=tuple(sorted(discovered)),
        pipeline_steps=tuple(name for name, _ in pipeline.steps),
    )
    _write_manifest(destination.with_name(destination.name + ".manifest.json"), manifest.as_dict())
    return manifest


def load_model_artifact(
    artifact_path: str | Path,
    *,
    expected_algorithm_id: str | None = None,
    expected_artifact_sha256: str | None = None,
    expected_artifact_size: int | None = None,
    expected_manifest_metadata: dict[str, object] | None = None,
) -> Pipeline:
    """Verify integrity, versions, fixed trust boundary and structure before loading.

    Optional expected values bind a manifest to immutable metadata held outside the artifact
    (for example, the digest and manifest snapshot persisted with a registered model version).
    """
    source = Path(artifact_path)
    try:
        raw = json.loads(
            source.with_name(source.name + ".manifest.json").read_text(encoding="utf-8")
        )
        if (
            not isinstance(raw, dict)
            or type(raw.get("schema_version")) is not int
            or not isinstance(raw.get("format"), str)
            or not isinstance(raw.get("algorithm_id"), str)
            or not isinstance(raw.get("task_type"), str)
            or not isinstance(raw.get("matrix_format"), str)
            or not isinstance(raw.get("feature_names"), list)
            or not raw["feature_names"]
            or any(not isinstance(item, str) or not item for item in raw["feature_names"])
            or type(raw.get("artifact_size")) is not int
            or not isinstance(raw.get("sha256"), str)
            or re.fullmatch(r"[0-9a-f]{64}", raw["sha256"]) is None
            or not isinstance(raw.get("library_versions"), dict)
            or not isinstance(raw.get("trusted_types"), list)
            or any(not isinstance(item, str) for item in raw["trusted_types"])
            or raw["trusted_types"] != sorted(set(raw["trusted_types"]))
            or not isinstance(raw.get("pipeline_steps"), list)
            or any(not isinstance(item, str) for item in raw["pipeline_steps"])
        ):
            raise ValueError("Invalid manifest field types or values.")
        manifest = ArtifactManifest(
            schema_version=raw["schema_version"],
            format=raw["format"],
            algorithm_id=raw["algorithm_id"],
            task_type=raw["task_type"],
            matrix_format=raw["matrix_format"],
            feature_names=tuple(raw["feature_names"]),
            artifact_size=raw["artifact_size"],
            sha256=raw["sha256"],
            library_versions=raw["library_versions"],
            trusted_types=tuple(raw["trusted_types"]),
            pipeline_steps=tuple(raw["pipeline_steps"]),
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ModelArtifactError(
            "artifact_manifest_invalid", "Artifact manifest is missing or invalid."
        ) from exc
    if (
        type(manifest.schema_version) is not int
        or not isinstance(manifest.algorithm_id, str)
        or manifest.task_type not in {"classification", "regression"}
        or manifest.matrix_format not in {"dense", "sparse"}
        or not manifest.feature_names
        or any(not isinstance(item, str) or not item for item in manifest.feature_names)
        or type(manifest.artifact_size) is not int
        or manifest.artifact_size <= 0
        or not isinstance(manifest.sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", manifest.sha256) is None
        or not isinstance(manifest.library_versions, dict)
        or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in manifest.library_versions.items()
        )
        or any(not isinstance(item, str) for item in manifest.trusted_types)
        or any(not isinstance(item, str) for item in manifest.pipeline_steps)
    ):
        raise ModelArtifactError(
            "artifact_manifest_invalid", "Artifact manifest fields have invalid types or values."
        )
    if manifest.schema_version != _SCHEMA_VERSION or manifest.format != "skops":
        raise ModelArtifactError(
            "artifact_format_unsupported", "Artifact schema or format is unsupported."
        )
    if expected_algorithm_id is not None and manifest.algorithm_id != expected_algorithm_id:
        raise ModelArtifactError(
            "artifact_algorithm_mismatch",
            "Artifact algorithm does not match the requested algorithm.",
        )
    if expected_artifact_sha256 is not None and manifest.sha256 != expected_artifact_sha256:
        raise ModelArtifactError(
            "artifact_integrity_mismatch",
            "Artifact digest does not match the immutable registered model version.",
        )
    if expected_artifact_size is not None and manifest.artifact_size != expected_artifact_size:
        raise ModelArtifactError(
            "artifact_integrity_mismatch",
            "Artifact size does not match the immutable registered model version.",
        )
    if expected_manifest_metadata is not None:
        actual_manifest = manifest.as_dict()
        if any(
            actual_manifest.get(name) != expected_value
            for name, expected_value in expected_manifest_metadata.items()
        ):
            raise ModelArtifactError(
                "artifact_metadata_mismatch",
                "Artifact manifest does not match the immutable registered model version.",
            )
    if manifest.library_versions != _library_versions():
        raise ModelArtifactError(
            "artifact_version_mismatch",
            "Artifact ML library versions do not match this environment.",
        )
    try:
        if source.stat().st_size != manifest.artifact_size or _digest(source) != manifest.sha256:
            raise ModelArtifactError(
                "artifact_integrity_mismatch",
                "Artifact size or SHA-256 digest does not match its manifest.",
            )
        discovered = set(sio.get_untrusted_types(file=source))
    except OSError as exc:
        raise ModelArtifactError(
            "artifact_missing", "Artifact file is missing or unreadable."
        ) from exc
    if discovered != set(manifest.trusted_types) or discovered - TRUSTED_TYPES:
        raise ModelArtifactError(
            "artifact_unsupported_type",
            "Artifact contains unapproved or manifest-mismatched untrusted types.",
        )
    try:
        pipeline = sio.load(source, trusted=sorted(TRUSTED_TYPES))
        _validate_pipeline(pipeline, manifest.algorithm_id, manifest.matrix_format)  # type: ignore[arg-type]
    except ModelArtifactError:
        raise
    except Exception as exc:
        raise ModelArtifactError(
            "artifact_load_failed", f"Safe skops load failed: {str(exc).splitlines()[0]}"
        ) from exc
    if tuple(name for name, _ in pipeline.steps) != manifest.pipeline_steps:
        raise ModelArtifactError(
            "artifact_invalid_structure", "Pipeline step names do not match the manifest."
        )
    if (
        tuple(str(item) for item in pipeline.named_steps["preprocessor"].get_feature_names_out())
        != manifest.feature_names
    ):
        raise ModelArtifactError(
            "artifact_feature_mismatch", "Feature names do not match the manifest."
        )
    if manifest.task_type != get_algorithm_spec(manifest.algorithm_id).task_type:
        raise ModelArtifactError(
            "artifact_algorithm_mismatch", "Manifest task does not match the algorithm catalog."
        )
    return pipeline


__all__ = [
    "ArtifactManifest",
    "ModelArtifactError",
    "TRUSTED_TYPES",
    "load_model_artifact",
    "save_model_artifact",
]

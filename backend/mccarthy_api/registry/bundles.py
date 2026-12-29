"""Bounded, verified ZIP exports for registered model versions."""

from __future__ import annotations

import importlib.metadata
import json
import os
import re
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from pprint import pformat

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import (
    StorageUnavailable,
    ensure_storage_reserve,
    resolve_storage_path,
    storage_root,
)
from mccarthy_api.registry.models import ModelVersion
from mccarthy_ml.algorithms import get_algorithm_catalog, get_algorithm_spec
from mccarthy_ml.artifacts import TRUSTED_TYPES, ModelArtifactError, load_model_artifact

MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_BUNDLE_OVERHEAD_BYTES = 256 * 1024
_VERSION_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.!+_-]{0,63}\Z")
_PINNED_MANIFEST_PACKAGES = {
    "numpy": "numpy",
    "scipy": "scipy",
    "scikit-learn": "scikit-learn",
    "skops": "skops",
}


class ModelBundleError(RuntimeError):
    """Safe, user-facing failure while exporting a registered model bundle."""

    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class ModelBundle:
    """A private temporary archive that the response must remove after streaming."""

    path: Path
    filename: str


def _safe_filename(value: str, version_number: int) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^A-Za-z0-9]+", "-", normalized).strip("-").lower()[:64]
    return f"{stem or 'model'}-v{version_number}.zip"


def _read_manifest(path: Path, version: ModelVersion) -> tuple[bytes, dict[str, object]]:
    try:
        size = path.stat().st_size
        if size <= 0 or size > MAX_MANIFEST_BYTES or size != version.manifest_size_bytes:
            raise ModelBundleError(
                "model_bundle_invalid",
                "The registered model manifest is missing or does not match its saved size.",
            )
        content = path.read_bytes()
        manifest = json.loads(content)
    except ModelBundleError:
        raise
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        raise ModelBundleError(
            "model_bundle_invalid", "The registered model manifest could not be verified."
        ) from exc

    if not isinstance(manifest, dict):
        raise ModelBundleError("model_bundle_invalid", "The registered model manifest is invalid.")

    expected_metadata = version.manifest_metadata
    for key in (
        "schema_version",
        "format",
        "algorithm_id",
        "task_type",
        "matrix_format",
        "feature_names",
        "library_versions",
        "trusted_types",
        "pipeline_steps",
    ):
        if manifest.get(key) != expected_metadata.get(key):
            raise ModelBundleError(
                "model_bundle_invalid",
                "The registered model manifest no longer matches its saved metadata.",
            )
    if (
        manifest.get("schema_version") != 1
        or manifest.get("format") != "skops"
        or manifest.get("algorithm_id") != version.algorithm_id
        or manifest.get("task_type") != version.task_type
        or manifest.get("matrix_format") != version.matrix_format
        or manifest.get("artifact_size") != version.artifact_size_bytes
        or manifest.get("sha256") != version.artifact_sha256
    ):
        raise ModelBundleError(
            "model_bundle_invalid", "The registered model manifest failed its integrity checks."
        )
    return content, manifest


def _requirements(manifest: dict[str, object], algorithm_id: str) -> bytes:
    versions = manifest.get("library_versions")
    if not isinstance(versions, dict):
        raise ModelBundleError("model_bundle_invalid", "The model dependency metadata is invalid.")

    spec = get_algorithm_spec(algorithm_id)
    package_versions: dict[str, str] = {}
    for manifest_name, package_name in _PINNED_MANIFEST_PACKAGES.items():
        value = versions.get(manifest_name)
        if not isinstance(value, str) or _VERSION_PATTERN.fullmatch(value) is None:
            raise ModelBundleError(
                "model_bundle_invalid", "The model is missing a valid dependency version pin."
            )
        package_versions[package_name] = value

    if spec.optional_module is not None:
        optional_version = versions.get(spec.optional_module)
        if (
            not isinstance(optional_version, str)
            or optional_version == "not-installed"
            or _VERSION_PATTERN.fullmatch(optional_version) is None
        ):
            raise ModelBundleError(
                "model_bundle_invalid",
                "The model's optional runtime dependency is not available in its manifest.",
            )
        package_versions[spec.optional_module] = optional_version

    # pandas is used to supply the named raw columns expected by the saved ColumnTransformer.
    # The artifact schema predates pandas version recording, so pin the shared training/API runtime.
    try:
        package_versions["pandas"] = importlib.metadata.version("pandas")
    except importlib.metadata.PackageNotFoundError as exc:
        raise ModelBundleError(
            "model_bundle_environment_unavailable",
            "The prediction environment is missing a required dependency.",
            503,
        ) from exc

    for value in package_versions.values():
        if _VERSION_PATTERN.fullmatch(value) is None:
            raise ModelBundleError("model_bundle_invalid", "A dependency version pin is invalid.")

    return (
        "\n".join(f"{name}=={value}" for name, value in sorted(package_versions.items())) + "\n"
    ).encode()


def _predict_script() -> bytes:
    trusted = tuple(sorted(TRUSTED_TYPES))
    algorithms = {
        item.id: (item.estimator_module, item.estimator_class, item.task_type)
        for item in get_algorithm_catalog()
    }
    source = '''"""Safe example prediction for this exported McCarthy AI model bundle."""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import json
import sys
from pathlib import Path

import pandas as pd
import skops.io as sio
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

TRUSTED_TYPES = frozenset(__TRUSTED_TYPES__)
ALGORITHMS = __ALGORITHMS__
MANIFEST_PATH = Path(__file__).with_name("manifest.json")
ARTIFACT_PATH = Path(__file__).with_name("model.skops")


def load_verified_model():
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1 or manifest.get("format") != "skops":
        raise ValueError("Unsupported model bundle format.")

    algorithm_id = manifest.get("algorithm_id")
    if algorithm_id not in ALGORITHMS:
        raise ValueError("The model algorithm is not supported by this example.")

    artifact_bytes = ARTIFACT_PATH.read_bytes()
    if (
        len(artifact_bytes) != manifest.get("artifact_size")
        or hashlib.sha256(artifact_bytes).hexdigest() != manifest.get("sha256")
    ):
        raise ValueError("The model artifact failed its integrity check.")

    declared_types = manifest.get("trusted_types")
    discovered_types = set(sio.get_untrusted_types(file=ARTIFACT_PATH))
    if (
        not isinstance(declared_types, list)
        or declared_types != sorted(set(declared_types))
        or discovered_types != set(declared_types)
        or discovered_types - TRUSTED_TYPES
    ):
        raise ValueError("The model contains types outside the fixed safe-load policy.")

    library_versions = manifest.get("library_versions")
    if not isinstance(library_versions, dict):
        raise ValueError("The model dependency metadata is invalid.")
    required = ["numpy", "scipy", "scikit-learn", "skops"]
    module_name = ALGORITHMS[algorithm_id][0]
    if module_name == "xgboost":
        required.append("xgboost")
    for package in required:
        expected = library_versions.get(package)
        if not isinstance(expected, str) or expected == "not-installed":
            raise ValueError("A required model dependency is missing from the manifest.")
        if importlib.metadata.version(package) != expected:
            raise ValueError(f"Installed {package} does not match the model manifest.")

    pipeline = sio.load(ARTIFACT_PATH, trusted=sorted(TRUSTED_TYPES))
    if type(pipeline) is not Pipeline:
        raise ValueError("The artifact is not an approved scikit-learn pipeline.")
    matrix_format = manifest.get("matrix_format")
    expected_steps = ["preprocessor", *( ["ensure_sparse"] if matrix_format == "sparse" else [] ), "estimator"]
    if [name for name, _ in pipeline.steps] != expected_steps:
        raise ValueError("The pipeline steps do not match the approved contract.")
    preprocessor = pipeline.named_steps["preprocessor"]
    if type(preprocessor) is not ColumnTransformer:
        raise ValueError("The pipeline preprocessor is not approved.")
    module_name, class_name, task_type = ALGORITHMS[algorithm_id]
    expected_estimator = getattr(importlib.import_module(module_name), class_name)
    if type(pipeline.named_steps["estimator"]) is not expected_estimator:
        raise ValueError("The estimator does not match the model manifest.")
    if manifest.get("task_type") != task_type:
        raise ValueError("The model task does not match its algorithm.")
    feature_names = manifest.get("feature_names")
    actual_features = [str(item) for item in preprocessor.get_feature_names_out()]
    if not isinstance(feature_names, list) or actual_features != feature_names:
        raise ValueError("The feature names do not match the saved preprocessor.")
    raw_feature_names = []
    for _, _, columns in preprocessor.transformers_:
        if not isinstance(columns, list) or len(columns) != 1 or not isinstance(columns[0], str):
            raise ValueError("The preprocessor contains an unsupported raw-feature mapping.")
        raw_feature_names.append(columns[0])
    if not raw_feature_names or len(raw_feature_names) != len(set(raw_feature_names)):
        raise ValueError("The preprocessor raw-feature mapping is invalid.")
    return pipeline, raw_feature_names


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python predict.py <JSON object>")
    try:
        values = json.loads(sys.argv[1])
        if not isinstance(values, dict):
            raise ValueError("Input must be one JSON object of raw feature values.")
        pipeline, feature_names = load_verified_model()
        if set(values) != set(feature_names):
            missing = sorted(set(feature_names) - set(values))
            extra = sorted(set(values) - set(feature_names))
            raise ValueError(f"Input feature names do not match; missing={missing}, extra={extra}.")
        frame = pd.DataFrame([{name: values[name] for name in feature_names}], columns=feature_names)
        prediction = pipeline.predict(frame)
        print(json.dumps(prediction.tolist(), allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, ImportError) as exc:
        raise SystemExit(f"Prediction failed safely: {exc}") from exc


if __name__ == "__main__":
    main()
'''
    source = source.replace("__TRUSTED_TYPES__", repr(trusted))
    source = source.replace("__ALGORITHMS__", pformat(algorithms, sort_dicts=True))
    return source.encode("utf-8")


def create_model_bundle(settings: Settings, model_name: str, version: ModelVersion) -> ModelBundle:
    """Verify and package one model version using private, bounded disk storage."""
    artifact_path = resolve_storage_path(settings, version.artifact_storage_key)
    manifest_path = resolve_storage_path(settings, f"{version.artifact_storage_key}.manifest.json")
    try:
        artifact_size = artifact_path.stat().st_size
        if not artifact_path.is_file() or artifact_size <= 0:
            raise ModelBundleError(
                "model_bundle_unavailable", "The registered model artifact is unavailable."
            )
        if artifact_size != version.artifact_size_bytes:
            raise ModelBundleError(
                "model_bundle_invalid",
                "The registered model artifact no longer matches its saved size.",
            )
        manifest_bytes, manifest = _read_manifest(manifest_path, version)
        # The common loader verifies the digest, fixed skops trust list, dependency compatibility,
        # pipeline structure and algorithm metadata immediately before packaging.
        load_model_artifact(artifact_path, expected_algorithm_id=version.algorithm_id)
    except ModelBundleError:
        raise
    except ModelArtifactError as exc:
        raise ModelBundleError(
            "model_bundle_invalid",
            "The registered model artifact failed integrity or compatibility checks.",
        ) from exc
    except StorageUnavailable:
        raise
    except OSError as exc:
        raise StorageUnavailable(
            "The registered model files could not be inspected safely."
        ) from exc

    requirements = _requirements(manifest, version.algorithm_id)
    prediction_script = _predict_script()
    estimated_size = (
        artifact_size
        + len(manifest_bytes)
        + len(requirements)
        + len(prediction_script)
        + MAX_BUNDLE_OVERHEAD_BYTES
    )
    maximum_size = settings.user_storage_quota_mb * 1024 * 1024 + MAX_BUNDLE_OVERHEAD_BYTES
    if estimated_size > maximum_size:
        raise ModelBundleError(
            "model_bundle_too_large",
            "This model bundle exceeds the configured export size limit.",
            413,
        )

    ensure_storage_reserve(settings, estimated_size)
    root = storage_root(settings)
    temporary_dir = root / ".downloads"
    try:
        temporary_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(temporary_dir, 0o700)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="model-bundle-", suffix=".zip", dir=temporary_dir
        )
        os.chmod(temporary_name, 0o600)
        os.close(descriptor)
    except OSError as exc:
        raise StorageUnavailable("Temporary model export storage is unavailable.") from exc

    bundle_path = Path(temporary_name)
    try:
        with zipfile.ZipFile(bundle_path, mode="w", compression=zipfile.ZIP_STORED) as archive:
            archive.write(artifact_path, arcname="model.skops")
            archive.writestr("manifest.json", manifest_bytes)
            archive.writestr("requirements.txt", requirements)
            archive.writestr("predict.py", prediction_script)
        if bundle_path.stat().st_size > estimated_size:
            raise ModelBundleError(
                "model_bundle_too_large",
                "The generated model bundle exceeded its safe size bound.",
                413,
            )
    except Exception:
        bundle_path.unlink(missing_ok=True)
        raise

    return ModelBundle(
        path=bundle_path, filename=_safe_filename(model_name, version.version_number)
    )

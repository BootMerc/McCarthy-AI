"""Inference-only artifact loading, cache, admission and deadline controls (ADR-0002)."""

from __future__ import annotations

import math
import re
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from threading import BoundedSemaphore, Lock, RLock
from time import monotonic
from typing import Literal, TypeVar
from uuid import UUID

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import StorageUnavailable, resolve_storage_path
from mccarthy_ml.artifacts import ModelArtifactError, load_model_artifact

MEBIBYTE = 1024 * 1024
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
FeatureKind = Literal["numeric", "categorical"]
_FutureResult = TypeVar("_FutureResult")


class InferenceRuntimeError(RuntimeError):
    """Stable, non-sensitive failure raised by the inference runtime."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 503,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class ArtifactDescriptor:
    """Immutable database metadata required to verify and load one model version."""

    model_version_id: UUID
    artifact_storage_key: str
    artifact_size_bytes: int
    artifact_sha256: str
    manifest_size_bytes: int
    manifest_metadata: dict[str, object]
    algorithm_id: str
    task_type: str
    matrix_format: str


@dataclass(frozen=True, slots=True)
class InputFeature:
    """Raw input feature inferred from the fitted, verified preprocessor."""

    name: str
    kind: FeatureKind


@dataclass(frozen=True, slots=True)
class LoadedArtifact:
    """A verified fitted pipeline and its raw input contract."""

    model_version_id: UUID
    artifact_sha256: str
    pipeline: Pipeline
    input_features: tuple[InputFeature, ...]
    artifact_size_bytes: int
    estimated_memory_bytes: int


@dataclass(frozen=True, slots=True)
class PredictionResult:
    """One JSON-safe prediction and optional finite classification scores."""

    prediction: object
    score_type: Literal["probability", "decision"] | None = None
    scores: tuple[dict[str, object], ...] = ()


def _json_scalar(value: object) -> object:
    """Convert one NumPy/Python scalar to JSON-safe data or reject it."""
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    raise InferenceRuntimeError(
        "prediction_output_invalid",
        "The model produced a value that cannot be represented as finite JSON.",
        status_code=502,
    )


def _classification_scores(
    estimator: object, matrix: object
) -> tuple[Literal["probability", "decision"] | None, tuple[dict[str, object], ...]]:
    """Return supported finite class scores; omit optional scores when unavailable."""
    raw_classes = getattr(estimator, "classes_", None)
    if raw_classes is None:
        return None, ()
    classes = np.asarray(raw_classes).reshape(-1)
    if classes.size < 2:
        return None, ()

    probability_method = getattr(estimator, "predict_proba", None)
    if callable(probability_method):
        try:
            values = np.asarray(probability_method(matrix))
        except Exception:
            values = np.asarray([])
        if (
            values.shape == (1, classes.size)
            and np.isfinite(values).all()
            and np.all(values >= 0)
            and np.all(values <= 1)
        ):
            try:
                scores = tuple(
                    {"label": _json_scalar(label), "score": float(score)}
                    for label, score in zip(classes, values[0], strict=True)
                )
            except (InferenceRuntimeError, TypeError, ValueError):
                scores = ()
            if scores:
                return "probability", scores

    decision_method = getattr(estimator, "decision_function", None)
    if callable(decision_method):
        try:
            values = np.asarray(decision_method(matrix))
        except Exception:
            values = np.asarray([])
        if not np.isfinite(values).all():
            return None, ()
        if values.shape == (1,) and classes.size == 2:
            try:
                return "decision", ({"label": _json_scalar(classes[1]), "score": float(values[0])},)
            except (InferenceRuntimeError, TypeError, ValueError):
                return None, ()
        if values.shape == (1, classes.size):
            try:
                scores = tuple(
                    {"label": _json_scalar(label), "score": float(score)}
                    for label, score in zip(classes, values[0], strict=True)
                )
            except (InferenceRuntimeError, TypeError, ValueError):
                return None, ()
            return ("decision", scores) if scores else (None, ())
    return None, ()


def _run_prediction(pipeline: Pipeline, features: pd.DataFrame) -> PredictionResult:
    """Compute one prediction and optional scores inside the bounded worker task."""
    preprocessing = pipeline[:-1]
    matrix = preprocessing.transform(features) if preprocessing.steps else features
    estimator = pipeline.named_steps["estimator"]
    values = np.asarray(estimator.predict(matrix)).reshape(-1)
    if values.size != 1:
        raise InferenceRuntimeError(
            "prediction_output_invalid",
            "The model did not return exactly one prediction for the supplied record.",
            status_code=502,
        )
    prediction = _json_scalar(values[0])
    score_type, scores = _classification_scores(estimator, matrix)
    return PredictionResult(prediction=prediction, score_type=score_type, scores=scores)


def _input_features(pipeline: Pipeline) -> tuple[InputFeature, ...]:
    """Derive ordered raw feature names/types from the fitted ColumnTransformer."""
    preprocessor = pipeline.named_steps.get("preprocessor")
    names = getattr(preprocessor, "feature_names_in_", None)
    if names is None:
        raise ModelArtifactError(
            "artifact_feature_mismatch", "The fitted preprocessor has no raw feature schema."
        )

    kinds: dict[str, FeatureKind] = {}
    for _, transformer, columns in preprocessor.transformers_:
        if not isinstance(columns, list) or len(columns) != 1 or not isinstance(columns[0], str):
            raise ModelArtifactError(
                "artifact_invalid_structure", "The fitted preprocessor has an invalid input schema."
            )
        name = columns[0]
        steps = getattr(transformer, "named_steps", None)
        if not isinstance(steps, dict) or "imputer" not in steps:
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "The fitted preprocessor contains an unsupported feature step.",
            )
        kind: FeatureKind = "categorical" if "encoder" in steps else "numeric"
        if name in kinds:
            raise ModelArtifactError(
                "artifact_invalid_structure",
                "The fitted preprocessor contains duplicate raw features.",
            )
        kinds[name] = kind

    ordered_names = tuple(str(name) for name in names)
    if (
        not ordered_names
        or any(not name for name in ordered_names)
        or len(set(ordered_names)) != len(ordered_names)
        or set(ordered_names) != set(kinds)
    ):
        raise ModelArtifactError(
            "artifact_feature_mismatch", "The fitted raw feature schema is inconsistent."
        )
    return tuple(InputFeature(name=name, kind=kinds[name]) for name in ordered_names)


def load_verified_artifact(
    settings: Settings,
    descriptor: ArtifactDescriptor,
    *,
    cache_size_factor: float,
    cache_budget_bytes: int,
) -> LoadedArtifact:
    """Load only an artifact that matches its immutable database snapshot and cache budget."""
    if (
        descriptor.artifact_size_bytes <= 0
        or descriptor.manifest_size_bytes <= 0
        or _SHA256_PATTERN.fullmatch(descriptor.artifact_sha256) is None
        or not descriptor.artifact_storage_key
    ):
        raise InferenceRuntimeError(
            "artifact_metadata_invalid",
            "The registered model version has invalid artifact metadata.",
            status_code=409,
        )

    estimated_bytes = math.ceil(descriptor.artifact_size_bytes * cache_size_factor)
    if estimated_bytes > cache_budget_bytes:
        raise InferenceRuntimeError(
            "artifact_exceeds_cache_budget",
            "The model exceeds the configured inference cache budget.",
            status_code=409,
        )

    try:
        artifact_path = resolve_storage_path(settings, descriptor.artifact_storage_key)
        manifest_path = resolve_storage_path(
            settings, f"{descriptor.artifact_storage_key}.manifest.json"
        )
        if not artifact_path.is_file() or not manifest_path.is_file():
            raise ModelArtifactError("artifact_missing", "The registered model files are missing.")
        if artifact_path.stat().st_size != descriptor.artifact_size_bytes:
            raise ModelArtifactError(
                "artifact_integrity_mismatch",
                "The artifact size does not match the registered model version.",
            )
        if manifest_path.stat().st_size != descriptor.manifest_size_bytes:
            raise ModelArtifactError(
                "artifact_metadata_mismatch",
                "The manifest size does not match the registered model version.",
            )
        pipeline = load_model_artifact(
            artifact_path,
            expected_algorithm_id=descriptor.algorithm_id,
            expected_artifact_sha256=descriptor.artifact_sha256,
            expected_artifact_size=descriptor.artifact_size_bytes,
            expected_manifest_metadata=descriptor.manifest_metadata,
        )
        features = _input_features(pipeline)
        if (
            descriptor.manifest_metadata.get("task_type") != descriptor.task_type
            or descriptor.manifest_metadata.get("matrix_format") != descriptor.matrix_format
        ):
            raise ModelArtifactError(
                "artifact_metadata_mismatch",
                "Artifact task or matrix metadata does not match the registered model version.",
            )
    except InferenceRuntimeError:
        raise
    except ModelArtifactError as exc:
        raise InferenceRuntimeError(
            exc.code,
            "The registered model artifact failed integrity or compatibility checks.",
            status_code=409,
        ) from exc
    except StorageUnavailable as exc:
        raise InferenceRuntimeError(
            "artifact_storage_unavailable",
            "The registered model artifact is currently unavailable.",
            status_code=503,
        ) from exc
    except OSError as exc:
        raise InferenceRuntimeError(
            "artifact_storage_unavailable",
            "The registered model artifact could not be inspected.",
            status_code=503,
        ) from exc

    return LoadedArtifact(
        model_version_id=descriptor.model_version_id,
        artifact_sha256=descriptor.artifact_sha256,
        pipeline=pipeline,
        input_features=features,
        artifact_size_bytes=descriptor.artifact_size_bytes,
        estimated_memory_bytes=estimated_bytes,
    )


@dataclass(frozen=True, slots=True)
class _CacheKey:
    model_version_id: UUID
    artifact_sha256: str


class InferenceArtifactCache:
    """Thread-safe LRU cache with single-flight loads and explicit version eviction."""

    def __init__(
        self,
        *,
        executor: ThreadPoolExecutor,
        maximum_models: int,
        maximum_bytes: int,
    ) -> None:
        self._executor = executor
        self._maximum_models = maximum_models
        self._maximum_bytes = maximum_bytes
        self._lock = RLock()
        self._items: OrderedDict[_CacheKey, LoadedArtifact] = OrderedDict()
        self._inflight: dict[_CacheKey, Future[LoadedArtifact]] = {}
        self._version_epochs: dict[UUID, int] = {}
        self._active_loads: dict[UUID, int] = {}
        self._used_bytes = 0

    def get_or_load(
        self,
        model_version_id: UUID,
        artifact_sha256: str,
        loader: Callable[[], LoadedArtifact],
    ) -> tuple[LoadedArtifact | None, Future[LoadedArtifact] | None, bool]:
        """Return a cached value or one shared future for the requested artifact."""
        key = _CacheKey(model_version_id, artifact_sha256)
        with self._lock:
            cached = self._items.get(key)
            if cached is not None:
                self._items.move_to_end(key)
                return cached, None, True

            existing = self._inflight.get(key)
            if existing is not None:
                return None, existing, False

            epoch = self._version_epochs.get(model_version_id, 0)
            future = self._executor.submit(loader)
            self._inflight[key] = future
            self._active_loads[model_version_id] = self._active_loads.get(model_version_id, 0) + 1

            def on_completed(completed: Future[LoadedArtifact]) -> None:
                self._complete_load(key, epoch, completed)

            future.add_done_callback(on_completed)
            return None, future, False

    def _complete_load(
        self,
        key: _CacheKey,
        epoch: int,
        future: Future[LoadedArtifact],
    ) -> None:
        try:
            loaded = future.result()
        except BaseException:
            loaded = None

        with self._lock:
            if self._inflight.get(key) is future:
                self._inflight.pop(key, None)
            active = self._active_loads.get(key.model_version_id, 0) - 1
            if active > 0:
                self._active_loads[key.model_version_id] = active
            else:
                self._active_loads.pop(key.model_version_id, None)

            if (
                loaded is not None
                and self._version_epochs.get(key.model_version_id, 0) == epoch
                and loaded.estimated_memory_bytes <= self._maximum_bytes
            ):
                self._insert(key, loaded)

            if key.model_version_id not in self._active_loads and not any(
                item.model_version_id == key.model_version_id for item in self._items
            ):
                self._version_epochs.pop(key.model_version_id, None)

    def _insert(self, key: _CacheKey, loaded: LoadedArtifact) -> None:
        previous = self._items.pop(key, None)
        if previous is not None:
            self._used_bytes -= previous.estimated_memory_bytes
        while self._items and (
            len(self._items) >= self._maximum_models
            or self._used_bytes + loaded.estimated_memory_bytes > self._maximum_bytes
        ):
            _, evicted = self._items.popitem(last=False)
            self._used_bytes -= evicted.estimated_memory_bytes
            if evicted.model_version_id not in self._active_loads and not any(
                item.model_version_id == evicted.model_version_id for item in self._items
            ):
                self._version_epochs.pop(evicted.model_version_id, None)
        self._items[key] = loaded
        self._used_bytes += loaded.estimated_memory_bytes

    def evict_version(self, model_version_id: UUID) -> None:
        """Evict all digests for a version and prevent older in-flight loads repopulating it."""
        with self._lock:
            for key in [item for item in self._items if item.model_version_id == model_version_id]:
                removed = self._items.pop(key)
                self._used_bytes -= removed.estimated_memory_bytes

            active = self._active_loads.get(model_version_id, 0)
            if active > 0 or model_version_id in self._version_epochs:
                self._version_epochs[model_version_id] = (
                    self._version_epochs.get(model_version_id, 0) + 1
                )

            # Existing futures keep running, but new requests after invalidation must not join
            # them. Their completion callback sees the old epoch and will not repopulate the LRU.
            for key in [
                item for item in self._inflight if item.model_version_id == model_version_id
            ]:
                self._inflight.pop(key, None)

            if active == 0:
                self._version_epochs.pop(model_version_id, None)

    def snapshot(self) -> dict[str, int]:
        """Return bounded, non-sensitive cache counters for tests and diagnostics."""
        with self._lock:
            return {
                "items": len(self._items),
                "used_bytes": self._used_bytes,
                "inflight": len(self._inflight),
            }


@dataclass(slots=True)
class _DeploymentSlots:
    semaphore: BoundedSemaphore
    users: int = 0


class InferenceAdmissionController:
    """Bound total and per-deployment work, including work that survives a 504 response."""

    def __init__(
        self,
        *,
        maximum_concurrency: int,
        maximum_per_deployment: int,
        queue_wait_ms: int,
    ) -> None:
        self._global = BoundedSemaphore(maximum_concurrency)
        self._maximum_per_deployment = maximum_per_deployment
        self._queue_wait_seconds = queue_wait_ms / 1000
        self._retry_after = max(1, math.ceil(self._queue_wait_seconds))
        self._lock = Lock()
        self._deployments: dict[UUID, _DeploymentSlots] = {}

    def acquire(self, deployment_id: UUID) -> InferenceLease:
        deadline = monotonic() + self._queue_wait_seconds
        if not self._global.acquire(timeout=max(0.0, deadline - monotonic())):
            raise InferenceRuntimeError(
                "inference_capacity_exceeded",
                "Inference capacity is temporarily full. Retry the request shortly.",
                status_code=503,
                retry_after=self._retry_after,
            )

        with self._lock:
            slots = self._deployments.get(deployment_id)
            if slots is None:
                slots = _DeploymentSlots(BoundedSemaphore(self._maximum_per_deployment))
                self._deployments[deployment_id] = slots
            slots.users += 1

        if not slots.semaphore.acquire(timeout=max(0.0, deadline - monotonic())):
            self._global.release()
            self._drop_user(deployment_id, slots)
            raise InferenceRuntimeError(
                "inference_capacity_exceeded",
                "This deployment is temporarily at its inference limit. Retry the request shortly.",
                status_code=503,
                retry_after=self._retry_after,
            )
        return InferenceLease(self, deployment_id, slots)

    def _drop_user(self, deployment_id: UUID, slots: _DeploymentSlots) -> None:
        with self._lock:
            slots.users -= 1
            if slots.users == 0 and self._deployments.get(deployment_id) is slots:
                self._deployments.pop(deployment_id, None)

    def _release(self, deployment_id: UUID, slots: _DeploymentSlots) -> None:
        slots.semaphore.release()
        self._global.release()
        self._drop_user(deployment_id, slots)


class InferenceLease:
    """An admission slot released now or when timed-out background work actually ends."""

    def __init__(
        self,
        controller: InferenceAdmissionController,
        deployment_id: UUID,
        slots: _DeploymentSlots,
    ) -> None:
        self._controller = controller
        self._deployment_id = deployment_id
        self._slots = slots
        self._lock = Lock()
        self._released = False
        self._deferred = False

    def defer_until(self, future: Future[_FutureResult]) -> None:
        """Keep the slot held after a deadline until the underlying thread finishes."""
        with self._lock:
            if self._released:
                return
            self._deferred = True
        future.add_done_callback(lambda _completed: self._release(force=True))

    def release(self) -> None:
        self._release(force=False)

    def _release(self, *, force: bool) -> None:
        with self._lock:
            if self._released or (self._deferred and not force):
                return
            self._released = True
        self._controller._release(self._deployment_id, self._slots)

    def __enter__(self) -> InferenceLease:
        return self

    def __exit__(self, *_: object) -> None:
        self.release()


class InferenceRuntime:
    """Process-local verified artifact runtime and bounded execution controls."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._executor = ThreadPoolExecutor(
            max_workers=settings.inference_max_concurrency,
            thread_name_prefix="mccarthy-inference",
        )
        self.cache = InferenceArtifactCache(
            executor=self._executor,
            maximum_models=settings.inference_cache_max_models,
            maximum_bytes=settings.inference_cache_max_mb * MEBIBYTE,
        )
        self.admission = InferenceAdmissionController(
            maximum_concurrency=settings.inference_max_concurrency,
            maximum_per_deployment=settings.inference_max_concurrency_per_deployment,
            queue_wait_ms=settings.inference_queue_wait_ms,
        )
        self._closed = False
        self._close_lock = Lock()

    def acquire(self, deployment_id: UUID) -> InferenceLease:
        """Acquire one global and one deployment slot within the configured queue deadline."""
        with self._close_lock:
            if self._closed:
                raise InferenceRuntimeError(
                    "inference_runtime_unavailable",
                    "The inference runtime is shutting down.",
                    status_code=503,
                )
        return self.admission.acquire(deployment_id)

    def _loader(self, descriptor: ArtifactDescriptor) -> Callable[[], LoadedArtifact]:
        def load() -> LoadedArtifact:
            return load_verified_artifact(
                self.settings,
                descriptor,
                cache_size_factor=self.settings.inference_cache_size_factor,
                cache_budget_bytes=self.settings.inference_cache_max_mb * MEBIBYTE,
            )

        return load

    def load_for_request(
        self,
        descriptor: ArtifactDescriptor,
        *,
        lease: InferenceLease,
    ) -> tuple[LoadedArtifact, bool]:
        """Get a cached artifact or wait for its shared load with the independent load deadline."""
        with self._close_lock:
            if self._closed:
                raise InferenceRuntimeError(
                    "inference_runtime_unavailable",
                    "The inference runtime is shutting down.",
                    status_code=503,
                )
        try:
            cached, future, cache_hit = self.cache.get_or_load(
                descriptor.model_version_id,
                descriptor.artifact_sha256,
                self._loader(descriptor),
            )
        except RuntimeError as exc:
            raise InferenceRuntimeError(
                "inference_runtime_unavailable",
                "The inference runtime is unavailable.",
                status_code=503,
            ) from exc
        if cached is not None:
            return cached, cache_hit
        assert future is not None
        try:
            return future.result(timeout=self.settings.inference_load_timeout_s), cache_hit
        except FutureTimeout as exc:
            if future.done():
                # The worker may itself have raised TimeoutError; surface that actual result.
                return future.result(), cache_hit
            if lease is not None:
                lease.defer_until(future)
            raise InferenceRuntimeError(
                "artifact_load_timeout",
                "The model artifact is taking too long to load.",
                status_code=504,
            ) from exc

    def predict(
        self,
        loaded: LoadedArtifact,
        features: pd.DataFrame,
        *,
        lease: InferenceLease,
    ) -> PredictionResult:
        """Run one fitted-pipeline prediction without releasing capacity on a 504."""
        try:
            future = self._executor.submit(_run_prediction, loaded.pipeline, features)
        except RuntimeError as exc:
            raise InferenceRuntimeError(
                "inference_runtime_unavailable",
                "The inference runtime is unavailable.",
                status_code=503,
            ) from exc
        try:
            return future.result(timeout=self.settings.inference_timeout_s)
        except FutureTimeout as exc:
            if future.done():
                return future.result()
            lease.defer_until(future)
            raise InferenceRuntimeError(
                "prediction_timeout",
                "The model prediction exceeded its execution deadline.",
                status_code=504,
            ) from exc

    def evict_version(self, model_version_id: UUID) -> None:
        """Invalidate every cached digest for a version and block stale in-flight cache fills."""
        self.cache.evict_version(model_version_id)

    def close(self) -> None:
        """Stop accepting work and wait for non-cancellable Python threads to finish."""
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        self._executor.shutdown(wait=True, cancel_futures=False)


def evict_cached_versions(
    runtime: InferenceRuntime | None,
    model_version_ids: tuple[UUID, ...] | list[UUID],
) -> None:
    """Invalidate artifacts after revocation, deactivation or confirmed deletion."""
    if runtime is None:
        return
    for model_version_id in set(model_version_ids):
        runtime.evict_version(model_version_id)


def validate_json_string_lengths(value: object, *, maximum_length: int) -> None:
    """Reject overlong JSON strings (including object keys) without recursive traversal."""
    pending: list[object] = [value]
    while pending:
        current = pending.pop()
        if isinstance(current, str):
            if len(current) > maximum_length:
                raise InferenceRuntimeError(
                    "prediction_string_too_long",
                    "A prediction input string exceeds the configured length limit.",
                    status_code=422,
                )
        elif isinstance(current, dict):
            for key, item in current.items():
                if isinstance(key, str) and len(key) > maximum_length:
                    raise InferenceRuntimeError(
                        "prediction_string_too_long",
                        "A prediction input key exceeds the configured length limit.",
                        status_code=422,
                    )
                pending.append(item)
        elif isinstance(current, (list, tuple)):
            pending.extend(current)

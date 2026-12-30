"""Concurrency, cache, timeout and safe-artifact tests for the CP3 runtime."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event, Lock
from typing import cast
from uuid import uuid4

import pandas as pd
import pytest
from sklearn.base import BaseEstimator  # type: ignore[import-untyped]
from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]

from mccarthy_api.core.settings import Settings
from mccarthy_api.deployments.inference_runtime import (
    ArtifactDescriptor,
    InferenceAdmissionController,
    InferenceArtifactCache,
    InferenceRuntime,
    InferenceRuntimeError,
    InputFeature,
    LoadedArtifact,
    evict_cached_versions,
    load_verified_artifact,
    validate_json_string_lengths,
)
from mccarthy_ml.artifacts import save_model_artifact
from mccarthy_ml.experiment_preview import (
    ExperimentPreviewConfig,
    FeaturePreparation,
    SplitPreparation,
)
from mccarthy_ml.training import run_training_evaluation

DATABASE_URL = "postgresql+psycopg://app_user:db-password-123@localhost:5432/app_db"
REDIS_URL = "redis://localhost:6379/0"


def make_settings(tmp_path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "development",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
        "secret_key": "s" * 40,
        "api_key_pepper": "p" * 40,
        "auth_rate_limit_pepper": "a" * 40,
        "storage_root": tmp_path,
    }
    values.update(overrides)
    return Settings(**values)


def _trained_descriptor(settings: Settings) -> ArtifactDescriptor:
    frame = pd.DataFrame(
        {
            "amount": range(80),
            "region": ["north" if index % 2 else "south" for index in range(80)],
            "target": ["yes" if index % 2 else "no" for index in range(80)],
        }
    )
    config = ExperimentPreviewConfig(
        task_type="classification",
        target_column="target",
        features=(
            FeaturePreparation("amount", "numeric", "mean"),
            FeaturePreparation("region", "categorical", "most_frequent"),
        ),
        split=SplitPreparation(
            train_percent=70,
            validation_percent=0,
            test_percent=30,
            random_seed=42,
            stratify=True,
        ),
        matrix_format="dense",
    )
    result = run_training_evaluation(frame, config, "logistic_regression", {"C": 1.0}, n_jobs=1)
    storage_key = "models/test-owner/test-model/version-1/model.skops"
    artifact_path = settings.storage_root / storage_key
    sample = frame.loc[:5, ["amount", "region"]]
    manifest = save_model_artifact(
        result.fitted_pipeline,
        artifact_path,
        algorithm_id=result.algorithm_id,
        task_type=result.task_type,
        matrix_format=result.matrix_format,
        feature_names=result.feature_names,
        verification_features=sample,
    )
    manifest_metadata = {
        key: manifest.as_dict()[key]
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
        )
    }
    return ArtifactDescriptor(
        model_version_id=uuid4(),
        artifact_storage_key=storage_key,
        artifact_size_bytes=artifact_path.stat().st_size,
        artifact_sha256=manifest.sha256,
        manifest_size_bytes=artifact_path.with_name(artifact_path.name + ".manifest.json")
        .stat()
        .st_size,
        manifest_metadata=manifest_metadata,
        algorithm_id=result.algorithm_id,
        task_type=result.task_type,
        matrix_format=result.matrix_format,
    )


def _loaded(
    version_id=None,
    digest: str = "a" * 64,
    estimated_bytes: int = 100,
) -> LoadedArtifact:
    return LoadedArtifact(
        model_version_id=version_id or uuid4(),
        artifact_sha256=digest,
        pipeline=cast(Pipeline, object()),
        input_features=(InputFeature("amount", "numeric"),),
        artifact_size_bytes=50,
        estimated_memory_bytes=estimated_bytes,
    )


def test_verified_artifact_uses_database_digest_and_manifest_snapshot(tmp_path) -> None:
    settings = make_settings(tmp_path)
    descriptor = _trained_descriptor(settings)

    loaded = load_verified_artifact(
        settings,
        descriptor,
        cache_size_factor=3,
        cache_budget_bytes=256 * 1024 * 1024,
    )

    assert loaded.model_version_id == descriptor.model_version_id
    assert loaded.artifact_sha256 == descriptor.artifact_sha256
    assert loaded.input_features == (
        InputFeature("amount", "numeric"),
        InputFeature("region", "categorical"),
    )
    assert loaded.estimated_memory_bytes == descriptor.artifact_size_bytes * 3


@pytest.mark.parametrize(
    ("field", "value", "expected_code"),
    [
        ("artifact_sha256", "0" * 64, "artifact_integrity_mismatch"),
        ("artifact_size_bytes", 1, "artifact_integrity_mismatch"),
        ("manifest_size_bytes", 1, "artifact_metadata_mismatch"),
    ],
)
def test_verified_artifact_rejects_database_snapshot_mismatch(
    tmp_path, field: str, value: object, expected_code: str
) -> None:
    settings = make_settings(tmp_path)
    descriptor = _trained_descriptor(settings)
    changed = descriptor.__class__(
        **{
            **{
                "model_version_id": descriptor.model_version_id,
                "artifact_storage_key": descriptor.artifact_storage_key,
                "artifact_size_bytes": descriptor.artifact_size_bytes,
                "artifact_sha256": descriptor.artifact_sha256,
                "manifest_size_bytes": descriptor.manifest_size_bytes,
                "manifest_metadata": descriptor.manifest_metadata,
                "algorithm_id": descriptor.algorithm_id,
                "task_type": descriptor.task_type,
                "matrix_format": descriptor.matrix_format,
            },
            field: value,
        }
    )

    with pytest.raises(InferenceRuntimeError) as caught:
        load_verified_artifact(
            settings,
            changed,
            cache_size_factor=3,
            cache_budget_bytes=256 * 1024 * 1024,
        )

    assert caught.value.code == expected_code
    assert caught.value.status_code == 409


def test_verified_artifact_rejects_models_that_exceed_the_configured_cache_budget(tmp_path) -> None:
    settings = make_settings(tmp_path)
    descriptor = _trained_descriptor(settings)

    with pytest.raises(InferenceRuntimeError) as caught:
        load_verified_artifact(
            settings,
            descriptor,
            cache_size_factor=100,
            cache_budget_bytes=1,
        )

    assert caught.value.code == "artifact_exceeds_cache_budget"
    assert caught.value.status_code == 409


def test_cache_single_flight_shares_one_load_and_returns_lru_hit() -> None:
    version_id = uuid4()
    expected = _loaded(version_id)
    started = Event()
    release = Event()
    calls = 0
    calls_lock = Lock()

    def loader() -> LoadedArtifact:
        nonlocal calls
        with calls_lock:
            calls += 1
        started.set()
        assert release.wait(timeout=3)
        return expected

    with ThreadPoolExecutor(max_workers=2) as executor:
        cache = InferenceArtifactCache(executor=executor, maximum_models=2, maximum_bytes=500)
        cached, first_future, first_hit = cache.get_or_load(
            version_id, expected.artifact_sha256, loader
        )
        assert cached is None and first_future is not None and first_hit is False
        assert started.wait(timeout=2)

        cached, second_future, second_hit = cache.get_or_load(
            version_id, expected.artifact_sha256, loader
        )
        assert cached is None and second_future is first_future and second_hit is False
        assert calls == 1

        release.set()
        assert first_future.result(timeout=3) is expected
        cached, future, cache_hit = cache.get_or_load(
            version_id,
            expected.artifact_sha256,
            lambda: pytest.fail("a cached artifact must not be loaded again"),
        )
        assert cached is expected and future is None and cache_hit is True
        assert cache.snapshot() == {"items": 1, "used_bytes": 100, "inflight": 0}


def test_cache_lru_evicts_by_entry_count_and_memory_budget() -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        cache = InferenceArtifactCache(executor=executor, maximum_models=1, maximum_bytes=150)
        first = _loaded(estimated_bytes=100)
        second = _loaded(estimated_bytes=100)

        first_future = cache.get_or_load(
            first.model_version_id, first.artifact_sha256, lambda: first
        )[1]
        assert first_future is not None
        assert first_future.result(timeout=2) is first

        second_future = cache.get_or_load(
            second.model_version_id, second.artifact_sha256, lambda: second
        )[1]
        assert second_future is not None
        assert second_future.result(timeout=2) is second
        assert cache.snapshot() == {"items": 1, "used_bytes": 100, "inflight": 0}

        first_future = cache.get_or_load(
            first.model_version_id, first.artifact_sha256, lambda: first
        )[1]
        assert first_future is not None
        assert first_future.result(timeout=2) is first
        assert cache.snapshot() == {"items": 1, "used_bytes": 100, "inflight": 0}


def test_cache_evicts_inflight_version_and_does_not_restore_stale_completion() -> None:
    version_id = uuid4()
    old_loaded = _loaded(version_id, digest="b" * 64)
    new_loaded = _loaded(version_id, digest="c" * 64)
    old_started = Event()
    new_started = Event()
    release_old = Event()
    release_new = Event()

    def old_loader() -> LoadedArtifact:
        old_started.set()
        assert release_old.wait(timeout=3)
        return old_loaded

    def new_loader() -> LoadedArtifact:
        new_started.set()
        assert release_new.wait(timeout=3)
        return new_loaded

    with ThreadPoolExecutor(max_workers=2) as executor:
        cache = InferenceArtifactCache(executor=executor, maximum_models=2, maximum_bytes=500)
        old_future = cache.get_or_load(version_id, old_loaded.artifact_sha256, old_loader)[1]
        assert old_future is not None and old_started.wait(timeout=2)
        cache.evict_version(version_id)

        new_future = cache.get_or_load(version_id, new_loaded.artifact_sha256, new_loader)[1]
        assert new_future is not None and new_started.wait(timeout=2)

        release_old.set()
        assert old_future.result(timeout=3) is old_loaded
        release_new.set()
        assert new_future.result(timeout=3) is new_loaded

        cached, future, hit = cache.get_or_load(
            version_id,
            new_loaded.artifact_sha256,
            lambda: pytest.fail("new value should be cached"),
        )
        assert cached is new_loaded and future is None and hit is True
        assert cache.snapshot() == {"items": 1, "used_bytes": 100, "inflight": 0}


def test_admission_controller_bounds_global_and_per_deployment_capacity() -> None:
    first_deployment = uuid4()
    second_deployment = uuid4()
    controller = InferenceAdmissionController(
        maximum_concurrency=2,
        maximum_per_deployment=1,
        queue_wait_ms=5,
    )
    first = controller.acquire(first_deployment)
    second = controller.acquire(second_deployment)

    with pytest.raises(InferenceRuntimeError) as per_deployment:
        controller.acquire(first_deployment)
    assert per_deployment.value.status_code == 503
    assert per_deployment.value.code == "inference_capacity_exceeded"
    assert per_deployment.value.retry_after == 1

    with pytest.raises(InferenceRuntimeError) as global_limit:
        controller.acquire(uuid4())
    assert global_limit.value.code == "inference_capacity_exceeded"

    first.release()
    second.release()
    with controller.acquire(first_deployment):
        pass


def test_deferred_lease_keeps_capacity_until_timed_out_work_finishes() -> None:
    deployment_id = uuid4()
    controller = InferenceAdmissionController(
        maximum_concurrency=1,
        maximum_per_deployment=1,
        queue_wait_ms=5,
    )
    lease = controller.acquire(deployment_id)
    pending: Future[str] = Future()
    lease.defer_until(pending)
    lease.release()

    with pytest.raises(InferenceRuntimeError):
        controller.acquire(deployment_id)

    pending.set_result("finished")
    with controller.acquire(deployment_id):
        pass


def test_cache_eviction_helper_deduplicates_versions_and_accepts_no_runtime() -> None:
    first = uuid4()
    second = uuid4()

    class RecordingRuntime:
        def __init__(self) -> None:
            self.evicted: list[object] = []

        def evict_version(self, model_version_id) -> None:
            self.evicted.append(model_version_id)

    runtime = RecordingRuntime()
    evict_cached_versions(cast(InferenceRuntime, runtime), [first, second, first])
    evict_cached_versions(None, [first])

    assert set(runtime.evicted) == {first, second}
    assert len(runtime.evicted) == 2


def test_runtime_load_timeout_retains_the_slot_until_shared_load_finishes(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import mccarthy_api.deployments.inference_runtime as runtime_module

    settings = make_settings(
        tmp_path,
        inference_load_timeout_s=1,
        inference_queue_wait_ms=5,
        inference_max_concurrency_per_deployment=1,
    )
    started = Event()
    release = Event()
    loaded = _loaded()

    def slow_loader(*_args, **_kwargs) -> LoadedArtifact:
        started.set()
        assert release.wait(timeout=3)
        return loaded

    monkeypatch.setattr(runtime_module, "load_verified_artifact", slow_loader)
    descriptor = ArtifactDescriptor(
        model_version_id=loaded.model_version_id,
        artifact_storage_key="models/test/model/model.skops",
        artifact_size_bytes=50,
        artifact_sha256=loaded.artifact_sha256,
        manifest_size_bytes=100,
        manifest_metadata={},
        algorithm_id="logistic_regression",
        task_type="classification",
        matrix_format="dense",
    )
    runtime = InferenceRuntime(settings)
    deployment_id = uuid4()
    lease = runtime.acquire(deployment_id)

    try:
        with pytest.raises(InferenceRuntimeError) as caught:
            runtime.load_for_request(descriptor, lease=lease)
        assert caught.value.code == "artifact_load_timeout"
        assert caught.value.status_code == 504
        assert started.wait(timeout=2)
        lease.release()
        with pytest.raises(InferenceRuntimeError):
            runtime.acquire(deployment_id)
        release.set()
    finally:
        release.set()
        lease.release()
        runtime.close()


class _BlockingEstimator(BaseEstimator):
    def __init__(self, started: Event, release: Event) -> None:
        self.started = started
        self.release = release

    def fit(self, _features: pd.DataFrame, _target: object = None) -> _BlockingEstimator:
        self.fitted_ = True
        return self

    def predict(self, _features: pd.DataFrame) -> list[str]:
        self.started.set()
        assert self.release.wait(timeout=3)
        return ["yes"]


def test_prediction_timeout_retains_the_slot_until_prediction_finishes(tmp_path) -> None:
    settings = make_settings(
        tmp_path,
        inference_timeout_s=1,
        inference_queue_wait_ms=5,
        inference_max_concurrency_per_deployment=1,
    )
    started = Event()
    release = Event()
    estimator = _BlockingEstimator(started, release)
    loaded = _loaded()
    pipeline = Pipeline([("estimator", estimator)])
    pipeline.named_steps["estimator"].fit(pd.DataFrame({"amount": [0, 1]}))
    loaded = LoadedArtifact(
        model_version_id=loaded.model_version_id,
        artifact_sha256=loaded.artifact_sha256,
        pipeline=pipeline,
        input_features=loaded.input_features,
        artifact_size_bytes=loaded.artifact_size_bytes,
        estimated_memory_bytes=loaded.estimated_memory_bytes,
    )
    deployment_id = uuid4()
    runtime = InferenceRuntime(settings)
    lease = runtime.acquire(deployment_id)

    try:
        with pytest.raises(InferenceRuntimeError) as caught:
            runtime.predict(loaded, pd.DataFrame({"amount": [1]}), lease=lease)
        assert caught.value.code == "prediction_timeout"
        assert caught.value.status_code == 504
        assert started.wait(timeout=2)
        lease.release()
        with pytest.raises(InferenceRuntimeError):
            runtime.acquire(deployment_id)
        release.set()
    finally:
        release.set()
        lease.release()
        runtime.close()


def test_runtime_rejects_load_requests_after_shutdown(tmp_path) -> None:
    runtime = InferenceRuntime(make_settings(tmp_path))
    deployment_id = uuid4()
    lease = runtime.acquire(deployment_id)
    loaded = _loaded()
    descriptor = ArtifactDescriptor(
        model_version_id=loaded.model_version_id,
        artifact_storage_key="models/test/model/model.skops",
        artifact_size_bytes=50,
        artifact_sha256=loaded.artifact_sha256,
        manifest_size_bytes=100,
        manifest_metadata={},
        algorithm_id="logistic_regression",
        task_type="classification",
        matrix_format="dense",
    )
    runtime.close()
    try:
        with pytest.raises(InferenceRuntimeError) as caught:
            runtime.load_for_request(descriptor, lease=lease)
        assert caught.value.code == "inference_runtime_unavailable"
        assert caught.value.status_code == 503
    finally:
        lease.release()


@pytest.mark.parametrize(
    ("value", "maximum", "should_raise"),
    [
        ({"amount": 3, "region": "north"}, 10, False),
        ({"region": "n" * 11}, 10, True),
        ({"k" * 11: "north"}, 10, True),
        ([{"nested": ["x" * 11]}], 10, True),
    ],
)
def test_json_string_length_guard_checks_values_and_object_keys(
    value: object, maximum: int, should_raise: bool
) -> None:
    if should_raise:
        with pytest.raises(InferenceRuntimeError) as caught:
            validate_json_string_lengths(value, maximum_length=maximum)
        assert caught.value.code == "prediction_string_too_long"
        assert caught.value.status_code == 422
    else:
        validate_json_string_lengths(value, maximum_length=maximum)

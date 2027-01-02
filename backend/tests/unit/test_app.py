"""FastAPI application startup and settings injection."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from fastapi import FastAPI

from mccarthy_api import app as app_module
from mccarthy_api._version import __version__
from mccarthy_api.app import create_app
from mccarthy_api.core.settings import Settings


def make_settings() -> Settings:
    """Build valid development settings without reading the local .env file."""
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
    )


def run_lifespan(app: FastAPI, check: Callable[[], None]) -> None:
    """Run the app lifespan once and execute a synchronous assertion while it is active."""

    async def exercise() -> None:
        async with app.router.lifespan_context(app):
            check()

    asyncio.run(exercise())


def test_app_factory_exposes_stable_api_metadata() -> None:
    app = create_app(settings=make_settings())

    assert app.title == "McCarthy AI API"
    assert app.version == __version__


def test_health_success_responses_are_explicit_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()
    health_schema = schema["components"]["schemas"]["HealthResponse"]

    assert health_schema["properties"]["status"]["enum"] == ["live", "ready"]
    for path in ("/health/live", "/health/ready"):
        success_schema = schema["paths"][path]["get"]["responses"]["200"]
        assert success_schema["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/HealthResponse"
        }


def test_authentication_api_is_present_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()

    expected = {
        ("get", "/auth/csrf"),
        ("post", "/auth/register"),
        ("post", "/auth/login"),
        ("get", "/auth/me"),
        ("post", "/auth/logout"),
        ("post", "/auth/logout-all"),
        ("patch", "/auth/profile"),
        ("patch", "/auth/password"),
    }
    actual = {
        (method, path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method in {"get", "post", "patch", "put", "delete"}
    }

    assert expected <= actual


def test_training_submission_api_is_present_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()

    operation = schema["paths"]["/datasets/{dataset_id}/versions/{version_id}/training-jobs"][
        "post"
    ]
    assert operation["responses"]["202"]["description"]
    request_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    assert request_schema["$ref"].endswith("/TrainingJobSubmissionRequest")


def test_training_monitoring_and_cancellation_api_are_present_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()

    assert "get" in schema["paths"]["/training-jobs/{job_id}"]
    assert "get" in schema["paths"]["/training-jobs/{job_id}/logs"]
    assert "post" in schema["paths"]["/training-jobs/{job_id}/cancel"]


def test_experiment_comparison_api_is_present_and_bounded_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()

    operation = schema["paths"]["/training-jobs/compare"]["post"]
    assert operation["responses"]["200"]["description"]
    request_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    request_model_name = request_schema["$ref"].rsplit("/", 1)[-1]
    job_ids = schema["components"]["schemas"][request_model_name]["properties"]["job_ids"]
    assert job_ids["minItems"] == 2
    assert job_ids["maxItems"] == 4

    response_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    response_model_name = response_schema["$ref"].rsplit("/", 1)[-1]
    response_model = schema["components"]["schemas"][response_model_name]
    assert response_model["properties"]["primary_partition"]["default"] == "test"


def test_model_registry_api_is_present_and_version_paths_are_not_exposed() -> None:
    schema = create_app(settings=make_settings()).openapi()
    expected = {
        ("post", "/models"),
        ("get", "/models"),
        ("get", "/models/{model_id}"),
        ("patch", "/models/{model_id}"),
        ("post", "/models/{model_id}/versions"),
        ("get", "/models/{model_id}/versions"),
        ("get", "/models/{model_id}/versions/{version_id}"),
    }
    actual = {
        (method, path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method in {"get", "post", "patch"}
    }

    assert expected <= actual
    version_schema = schema["components"]["schemas"]["ModelVersionResponse"]
    assert "artifact_sha256" in version_schema["properties"]
    assert "artifact_storage_key" not in version_schema["properties"]


def test_deployment_management_api_is_present_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()
    expected = {
        ("post", "/deployments"),
        ("get", "/deployments"),
        ("get", "/deployments/{deployment_id}"),
        ("post", "/deployments/{deployment_id}/activate"),
        ("post", "/deployments/{deployment_id}/deactivate"),
        ("post", "/deployments/{deployment_id}/api-keys"),
        ("get", "/deployments/{deployment_id}/api-keys"),
        ("post", "/deployments/{deployment_id}/api-keys/{api_key_id}/revoke"),
        ("post", "/deployments/{deployment_id}/api-keys/{api_key_id}/rotate"),
    }
    expected.add(("post", "/v1/deployments/{deployment_id}/predict"))
    actual = {
        (method, path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method in {"get", "post"}
    }

    assert expected <= actual
    deployment_schema = schema["components"]["schemas"]["DeploymentResponse"]
    assert "model_version_id" in deployment_schema["properties"]
    assert "artifact_storage_key" not in deployment_schema["properties"]
    assert deployment_schema["properties"]["status"]["enum"] == [
        "inactive",
        "active",
        "failed",
    ]

    key_create = schema["paths"]["/deployments/{deployment_id}/api-keys"]["post"]
    key_response_ref = key_create["responses"]["201"]["content"]["application/json"]["schema"][
        "$ref"
    ]
    key_response = schema["components"]["schemas"][key_response_ref.rsplit("/", 1)[-1]]
    assert "key" in key_response["properties"]
    key_list = schema["paths"]["/deployments/{deployment_id}/api-keys"]["get"]
    list_ref = key_list["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    list_schema = schema["components"]["schemas"][list_ref.rsplit("/", 1)[-1]]
    item_ref = list_schema["properties"]["items"]["items"]["$ref"]
    item_schema = schema["components"]["schemas"][item_ref.rsplit("/", 1)[-1]]
    assert "key" not in item_schema["properties"]
    assert "key_digest" not in item_schema["properties"]

    prediction = schema["paths"]["/v1/deployments/{deployment_id}/predict"]["post"]
    assert "authorization" in {
        parameter["name"].casefold()
        for parameter in prediction.get("parameters", [])
        if parameter.get("in") == "header"
    }


def test_confirmed_resource_deletion_apis_are_present_in_openapi() -> None:
    schema = create_app(settings=make_settings()).openapi()

    expected = {
        ("get", "/experiments/{job_id}/deletion-impact"),
        ("delete", "/experiments/{job_id}"),
        ("get", "/models/{model_id}/deletion-impact"),
        ("delete", "/models/{model_id}"),
        ("get", "/models/{model_id}/versions/{version_id}/deletion-impact"),
        ("delete", "/models/{model_id}/versions/{version_id}"),
    }
    actual = {
        (method, path)
        for path, operations in schema["paths"].items()
        for method in operations
        if method in {"get", "delete"}
    }
    assert expected <= actual

    impact_schema = schema["components"]["schemas"]["ResourceDeletionImpactResponse"]
    for field in ("experiments", "models", "model_versions", "files_by_kind", "blockers"):
        assert field in impact_schema["properties"]


def test_startup_attaches_injected_settings() -> None:
    settings = make_settings()
    app = create_app(settings=settings)
    inference_runtimes = []

    def assert_started() -> None:
        inference_runtimes.append(app.state.inference_runtime)
        assert app.state.inference_runtime.settings is settings

    run_lifespan(app, assert_started)

    assert app.state.settings is settings
    assert len(inference_runtimes) == 1
    assert inference_runtimes[0]._closed is True


def test_startup_loads_process_settings_by_default(monkeypatch) -> None:
    settings = make_settings()
    calls = 0

    def load_settings() -> Settings:
        nonlocal calls
        calls += 1
        return settings

    monkeypatch.setattr(app_module, "get_settings", load_settings)
    app = create_app()

    run_lifespan(app, lambda: None)

    assert calls == 1
    assert app.state.settings is settings

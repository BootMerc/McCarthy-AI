"""FastAPI application factory and process startup."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from redis import Redis
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from mccarthy_api._version import __version__
from mccarthy_api.accounts.dependencies import enforce_request_security
from mccarthy_api.accounts.router import router as authentication_router
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.health import check_dependencies
from mccarthy_api.core.observability import (
    RequestContextMiddleware,
    configure_logging,
    error_response,
    request_id_context,
)
from mccarthy_api.core.settings import Settings, get_settings
from mccarthy_api.datasets.middleware import UploadRequestLimitMiddleware
from mccarthy_api.datasets.router import router as datasets_router
from mccarthy_api.datasets.router import system_router
from mccarthy_api.deletion.router import experiment_router as experiment_deletion_router
from mccarthy_api.deletion.router import model_deletion_router
from mccarthy_api.deployments.api_keys_router import router as deployment_api_keys_router
from mccarthy_api.deployments.inference_middleware import InferenceRequestLimitMiddleware
from mccarthy_api.deployments.inference_router import (
    lifecycle_router as deployment_lifecycle_router,
)
from mccarthy_api.deployments.inference_router import (
    prediction_router,
)
from mccarthy_api.deployments.inference_runtime import InferenceRuntime
from mccarthy_api.deployments.router import router as deployments_router
from mccarthy_api.registry.router import router as registry_router
from mccarthy_api.training_router import router as training_router


class HealthResponse(BaseModel):
    """Typed success payload shared by the liveness and readiness endpoints."""

    status: Literal["live", "ready"]


def create_app(*, settings: Settings | None = None) -> FastAPI:
    """Create the API application; validate and attach settings during startup.

    ``settings`` is an optional injection point for tests. Normal application startup loads
    the cached process settings, so invalid configuration prevents the API from serving.
    """

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application_settings = settings if settings is not None else get_settings()
        application.state.settings = application_settings
        configure_logging(application_settings.log_level)

        database_engine = create_database_engine(application_settings)
        application.state.engine = database_engine
        inference_runtime: InferenceRuntime | None = None
        redis_client: Redis | None = None
        try:
            application.state.session_factory = create_session_factory(database_engine)
            inference_runtime = InferenceRuntime(application_settings)
            application.state.inference_runtime = inference_runtime
            redis_client = Redis.from_url(
                application_settings.redis_url.get_secret_value(),
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            application.state.redis = redis_client
            yield
        finally:
            if inference_runtime is not None:
                inference_runtime.close()
            if redis_client is not None:
                redis_client.close()
            database_engine.dispose()

    application = FastAPI(
        title="McCarthy AI API",
        version=__version__,
        lifespan=lifespan,
        dependencies=[Depends(enforce_request_security)],
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    # Request context is outermost so early body-limit rejections receive a request ID.
    application.add_middleware(UploadRequestLimitMiddleware)
    application.add_middleware(InferenceRequestLimitMiddleware)
    application.add_middleware(RequestContextMiddleware)

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        request_id = (
            getattr(request.state, "request_id", None) or request_id_context.get() or "unknown"
        )
        known_errors = {
            401: ("unauthorized", "Authentication is required."),
            403: ("forbidden", "You are not allowed to perform this action."),
            404: ("not_found", "The requested resource was not found."),
            405: ("method_not_allowed", "This method is not allowed for the requested resource."),
        }
        detail: dict[str, object] = exc.detail if isinstance(exc.detail, dict) else {}
        detail_code = detail.get("code")
        detail_message = detail.get("message")
        detail_remedies = detail.get("remedies")
        if isinstance(detail_code, str) and isinstance(detail_message, str):
            code = detail_code
            message = detail_message
        else:
            code, message = known_errors.get(
                exc.status_code,
                ("http_error", "The request could not be completed."),
            )
        remedies = (
            [item for item in detail_remedies if isinstance(item, str)]
            if isinstance(detail_remedies, list)
            else ["Check the request and try again."]
        )
        result = error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            remedies=remedies,
            request_id=request_id,
        )
        if exc.headers:
            result.headers.update(exc.headers)
        return result

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id = (
            getattr(request.state, "request_id", None) or request_id_context.get() or "unknown"
        )
        return error_response(
            status_code=422,
            code="validation_error",
            message="The request contains invalid data.",
            remedies=["Check the request fields and try again."],
            request_id=request_id,
        )

    @application.get("/health/live", tags=["health"], response_model=HealthResponse)
    def health_live() -> HealthResponse:
        """Report that the API process is running; do not contact backing services."""
        return HealthResponse(status="live")

    @application.get("/health/ready", tags=["health"], response_model=HealthResponse)
    def health_ready(request: Request) -> HealthResponse | JSONResponse:
        """Report readiness only when both PostgreSQL and Redis respond."""
        dependency_checks = check_dependencies(request.app.state.settings)
        if not all(dependency_checks.values()):
            request_id = (
                getattr(request.state, "request_id", None) or request_id_context.get() or "unknown"
            )
            return error_response(
                status_code=503,
                code="dependencies_unavailable",
                message="One or more required services are unavailable.",
                remedies=["Verify that PostgreSQL and Redis are running and reachable."],
                request_id=request_id,
            )
        return HealthResponse(status="ready")

    application.include_router(authentication_router)
    application.include_router(datasets_router)
    application.include_router(system_router)
    application.include_router(training_router)
    application.include_router(registry_router)
    application.include_router(deployments_router)
    application.include_router(deployment_lifecycle_router)
    application.include_router(deployment_api_keys_router)
    application.include_router(prediction_router)
    application.include_router(experiment_deletion_router)
    application.include_router(model_deletion_router)

    return application

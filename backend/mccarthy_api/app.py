"""FastAPI application factory and process startup."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.health import check_dependencies
from mccarthy_api.core.observability import (
    RequestContextMiddleware,
    configure_logging,
    error_response,
    request_id_context,
)
from mccarthy_api.core.settings import Settings, get_settings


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
        application.state.session_factory = create_session_factory(database_engine)
        try:
            yield
        finally:
            database_engine.dispose()

    application = FastAPI(
        title="McCarthy AI API",
        version="0.1.0",
        lifespan=lifespan,
    )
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
        code, message = known_errors.get(
            exc.status_code,
            ("http_error", "The request could not be completed."),
        )
        return error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            remedies=["Check the request and try again."],
            request_id=request_id,
        )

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

    return application

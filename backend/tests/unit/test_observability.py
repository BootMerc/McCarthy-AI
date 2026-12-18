"""Request IDs, safe errors, structured logs, and health routes."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import HTTPException

from mccarthy_api import app as app_module
from mccarthy_api.accounts.dependencies import enforce_request_security
from mccarthy_api.app import create_app
from mccarthy_api.core.observability import JsonLogFormatter, request_id_context
from mccarthy_api.core.settings import Settings


def make_settings() -> Settings:
    """Build valid development settings without reading the local .env file."""
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
    )


def call_asgi(
    app: Any,
    path: str,
    method: str = "GET",
    client_request_id: str | None = None,
) -> tuple[int, dict[str, str], dict[str, Any]]:
    """Call the ASGI app directly, avoiding an additional HTTP client dependency."""

    async def exercise() -> tuple[int, dict[str, str], dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        request_delivered = False

        async def receive() -> dict[str, Any]:
            nonlocal request_delivered
            if not request_delivered:
                request_delivered = True
                return {"type": "http.request", "body": b"", "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"testserver")]
            + (
                [(b"x-request-id", client_request_id.encode("ascii"))]
                if client_request_id is not None
                else []
            ),
            "client": ("testclient", 12345),
            "server": ("testserver", 80),
        }
        async with app.router.lifespan_context(app):
            await app(scope, receive, send)

        response_start = next(
            message for message in messages if message["type"] == "http.response.start"
        )
        response_body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        headers = {
            key.decode("latin-1"): value.decode("latin-1")
            for key, value in response_start["headers"]
        }
        return response_start["status"], headers, json.loads(response_body or b"{}")

    return asyncio.run(exercise())


def test_live_health_route_returns_request_id_header() -> None:
    app = create_app(settings=make_settings())

    status, headers, body = call_asgi(app, "/health/live")

    assert status == 200
    assert body == {"status": "live"}
    assert headers["x-request-id"]


def test_client_cannot_choose_the_request_id() -> None:
    app = create_app(settings=make_settings())

    status, headers, _ = call_asgi(
        app,
        "/health/live",
        client_request_id="client-controlled-id",
    )

    assert status == 200
    assert headers["x-request-id"] != "client-controlled-id"


def test_validation_errors_use_the_standard_envelope() -> None:
    app = create_app(settings=make_settings())
    # This synthetic route is only testing FastAPI's validation envelope, not auth.
    app.dependency_overrides[enforce_request_security] = lambda: None

    @app.get("/test/validate")
    def validate(required_value: int) -> dict[str, int]:
        return {"required_value": required_value}

    status, headers, body = call_asgi(app, "/test/validate")

    assert status == 422
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"] == headers["x-request-id"]


def test_http_errors_use_safe_envelope_and_match_request_id() -> None:
    app = create_app(settings=make_settings())
    app.dependency_overrides[enforce_request_security] = lambda: None

    @app.get("/test/missing")
    def missing() -> None:
        raise HTTPException(status_code=404, detail="internal-secret-detail")

    status, headers, body = call_asgi(app, "/test/missing")

    assert status == 404
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == headers["x-request-id"]
    assert "internal-secret-detail" not in json.dumps(body)


def test_unexpected_errors_return_safe_500_envelope() -> None:
    app = create_app(settings=make_settings())
    app.dependency_overrides[enforce_request_security] = lambda: None

    @app.get("/test/crash")
    def crash() -> None:
        raise RuntimeError("password=must-not-leak")

    status, headers, body = call_asgi(app, "/test/crash")

    assert status == 500
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["request_id"] == headers["x-request-id"]
    assert "must-not-leak" not in json.dumps(body)


def test_readiness_fails_when_a_dependency_is_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "check_dependencies",
        lambda settings: {"postgres": True, "redis": False},
    )
    app = create_app(settings=make_settings())

    status, headers, body = call_asgi(app, "/health/ready")

    assert status == 503
    assert body["error"]["code"] == "dependencies_unavailable"
    assert body["error"]["request_id"] == headers["x-request-id"]


def test_readiness_succeeds_when_both_dependencies_are_available(monkeypatch) -> None:
    monkeypatch.setattr(
        app_module,
        "check_dependencies",
        lambda settings: {"postgres": True, "redis": True},
    )
    app = create_app(settings=make_settings())

    status, _, body = call_asgi(app, "/health/ready")

    assert status == 200
    assert body == {"status": "ready"}


def test_json_log_formatter_includes_request_id_without_exception_text() -> None:
    token = request_id_context.set("test-request-id")
    try:
        record = logging.LogRecord(
            "mccarthy_api",
            logging.ERROR,
            __file__,
            1,
            "Unhandled request exception",
            (),
            None,
        )
        record.exception_type = "RuntimeError"
        formatted = JsonLogFormatter().format(record)
    finally:
        request_id_context.reset(token)

    payload = json.loads(formatted)
    assert payload["request_id"] == "test-request-id"
    assert payload["exception_type"] == "RuntimeError"
    assert "password" not in formatted


def test_json_log_formatter_emits_valid_json() -> None:
    record = logging.LogRecord(
        "mccarthy_api",
        logging.INFO,
        __file__,
        1,
        "API started",
        (),
        None,
    )

    payload = json.loads(JsonLogFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["message"] == "API started"

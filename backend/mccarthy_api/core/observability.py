"""Request correlation, safe error responses, and structured application logging."""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("mccarthy_api")


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    remedies: list[str],
    request_id: str,
) -> JSONResponse:
    """Build the stable, non-sensitive API error envelope."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "remedies": remedies,
                "request_id": request_id,
            }
        },
    )


class RequestContextMiddleware:
    """Assign a server-generated request ID and contain unexpected request failures."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid4())
        token = request_id_context.set(request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append(
                    (REQUEST_ID_HEADER.lower().encode("ascii"), request_id.encode("ascii"))
                )
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            logger.error(
                "Unhandled request exception",
                extra={"exception_type": type(exc).__name__},
            )
            response = error_response(
                status_code=500,
                code="internal_error",
                message="An unexpected error occurred.",
                remedies=["Retry the request. If the problem persists, contact support."],
                request_id=request_id,
            )
            await response(scope, receive, send_with_request_id)
        finally:
            request_id_context.reset(token)


class JsonLogFormatter(logging.Formatter):
    """Format log records as one JSON object per line without exception contents."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, str] = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = request_id_context.get()
        if request_id is not None:
            payload["request_id"] = request_id
        exception_type = getattr(record, "exception_type", None)
        if exception_type is not None:
            payload["exception_type"] = str(exception_type)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(level: str) -> None:
    """Configure the application logger once; do not alter third-party/root loggers."""
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)

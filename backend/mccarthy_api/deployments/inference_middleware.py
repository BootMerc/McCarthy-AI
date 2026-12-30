"""Enforce the inference body limit before a prediction request is JSON-decoded."""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mccarthy_api.core.observability import error_response
from mccarthy_api.core.settings import Settings


class _PredictionBodyTooLarge(Exception):
    """Internal signal used to stop reading an over-sized prediction body."""


class InferenceRequestLimitMiddleware:
    """Bound raw bytes for the versioned prediction route, including streamed bodies."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def _is_prediction(scope: Scope) -> bool:
        if scope.get("type") != "http" or scope.get("method", "").upper() != "POST":
            return False
        path = scope.get("path")
        if not isinstance(path, str):
            return False
        parts = path.strip("/").split("/")
        return (
            len(parts) == 4
            and parts[0] == "v1"
            and parts[1] == "deployments"
            and bool(parts[2])
            and parts[3] == "predict"
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self._is_prediction(scope):
            await self.app(scope, receive, send)
            return

        application = scope.get("app")
        settings = getattr(getattr(application, "state", None), "settings", None)
        if not isinstance(settings, Settings):
            await self.app(scope, receive, send)
            return

        maximum_bytes = settings.inference_max_body_bytes
        content_length = next(
            (
                value.decode("latin-1")
                for name, value in scope.get("headers", [])
                if name.lower() == b"content-length"
            ),
            None,
        )
        request_id = scope.get("state", {}).get("request_id", "unknown")

        async def reject() -> None:
            response = error_response(
                status_code=413,
                code="prediction_body_too_large",
                message="The prediction request exceeds the configured body-size limit.",
                remedies=["Send one smaller prediction record and try again."],
                request_id=request_id,
            )
            response.headers["Cache-Control"] = "no-store"
            await response(scope, receive, send)

        if content_length is not None:
            try:
                if int(content_length) < 0:
                    raise ValueError
                if int(content_length) > maximum_bytes:
                    await reject()
                    return
            except ValueError:
                response = error_response(
                    status_code=400,
                    code="invalid_content_length",
                    message="The prediction request has an invalid Content-Length header.",
                    remedies=["Retry with a valid JSON request body."],
                    request_id=request_id,
                )
                response.headers["Cache-Control"] = "no-store"
                await response(scope, receive, send)
                return

        received_bytes = 0

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                if isinstance(body, bytes):
                    received_bytes += len(body)
                if received_bytes > maximum_bytes:
                    raise _PredictionBodyTooLarge
            return message

        try:
            await self.app(scope, receive_with_limit, send)
        except _PredictionBodyTooLarge:
            await reject()

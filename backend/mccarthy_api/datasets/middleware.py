"""Bound multipart request bodies before Starlette spools uploaded files."""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mccarthy_api.core.observability import error_response
from mccarthy_api.core.settings import Settings

MEBIBYTE = 1024 * 1024
MAX_MULTIPART_OVERHEAD_BYTES = 256 * 1024


class _UploadBodyTooLarge(Exception):
    """Internal signal used to stop parsing an over-sized multipart request."""


class UploadRequestLimitMiddleware:
    """Cap total upload request bytes before Starlette writes multipart data to disk."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def _is_upload(scope: Scope) -> bool:
        method = scope.get("method")
        path = scope.get("path")
        if scope.get("type") != "http" or not isinstance(method, str) or method.upper() != "POST":
            return False
        if not isinstance(path, str):
            return False
        return path == "/datasets" or (path.startswith("/datasets/") and path.endswith("/versions"))

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self._is_upload(scope):
            await self.app(scope, receive, send)
            return

        application = scope.get("app")
        settings = getattr(getattr(application, "state", None), "settings", None)
        if not isinstance(settings, Settings):
            await self.app(scope, receive, send)
            return

        maximum_bytes = settings.max_upload_mb * MEBIBYTE + MAX_MULTIPART_OVERHEAD_BYTES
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
                code="upload_request_too_large",
                message="The upload request exceeds the configured size limit.",
                remedies=["Choose a smaller file and try again."],
                request_id=request_id,
            )
            await response(scope, receive, send)

        if content_length is not None:
            try:
                if int(content_length) > maximum_bytes:
                    await reject()
                    return
            except ValueError:
                # The ASGI server normally validates this header. Actual received bytes
                # are still counted below when a malformed value reaches the application.
                pass

        received_bytes = 0

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                if isinstance(body, bytes):
                    received_bytes += len(body)
                if received_bytes > maximum_bytes:
                    raise _UploadBodyTooLarge
            return message

        try:
            await self.app(scope, receive_with_limit, send)
        except _UploadBodyTooLarge:
            await reject()

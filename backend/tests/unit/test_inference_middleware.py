"""Raw prediction body-size enforcement before JSON parsing."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

from mccarthy_api.core.settings import Settings
from mccarthy_api.deployments.inference_middleware import InferenceRequestLimitMiddleware


def make_settings(maximum_bytes: int = 8) -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        inference_max_body_bytes=maximum_bytes,
    )


def call_middleware(
    *,
    path: str = "/v1/deployments/00000000-0000-0000-0000-000000000001/predict",
    method: str = "POST",
    headers: list[tuple[bytes, bytes]] | None = None,
    bodies: list[bytes] | None = None,
    maximum_bytes: int = 8,
) -> tuple[list[dict[str, Any]], bool]:
    messages: list[dict[str, Any]] = []
    invoked = False
    chunks = list(bodies or [b""])
    index = 0

    async def app(_scope, receive, send) -> None:
        nonlocal invoked
        invoked = True
        while True:
            message = await receive()
            if message["type"] != "http.request" or not message.get("more_body", False):
                break
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": b'{"ok":true}'})

    async def receive() -> dict[str, Any]:
        nonlocal index
        if index >= len(chunks):
            return {"type": "http.disconnect"}
        body = chunks[index]
        index += 1
        return {
            "type": "http.request",
            "body": body,
            "more_body": index < len(chunks),
        }

    async def send(message: dict[str, Any]) -> None:
        messages.append(message)

    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "headers": headers or [],
        "state": {"request_id": "inference-middleware-test"},
        "app": SimpleNamespace(state=SimpleNamespace(settings=make_settings(maximum_bytes))),
    }

    async def exercise() -> None:
        await InferenceRequestLimitMiddleware(app)(scope, receive, send)

    asyncio.run(exercise())
    return messages, invoked


def response(messages: list[dict[str, Any]]) -> tuple[int, dict[str, str], dict[str, Any]]:
    start = next(item for item in messages if item["type"] == "http.response.start")
    body = b"".join(
        item.get("body", b"") for item in messages if item["type"] == "http.response.body"
    )
    headers = {key.decode().lower(): value.decode() for key, value in start["headers"]}
    return start["status"], headers, json.loads(body or b"{}")


def test_prediction_content_length_is_rejected_before_application_reads_body() -> None:
    messages, invoked = call_middleware(headers=[(b"content-length", b"9")])

    status, headers, body = response(messages)
    assert status == 413
    assert headers["cache-control"] == "no-store"
    assert body["error"]["code"] == "prediction_body_too_large"
    assert body["error"]["request_id"] == "inference-middleware-test"
    assert invoked is False


def test_streamed_prediction_body_is_counted_without_content_length() -> None:
    messages, invoked = call_middleware(bodies=[b"12345", b"67890"])

    status, headers, body = response(messages)
    assert status == 413
    assert headers["cache-control"] == "no-store"
    assert body["error"]["code"] == "prediction_body_too_large"
    assert invoked is True


def test_prediction_body_at_limit_is_allowed() -> None:
    messages, invoked = call_middleware(headers=[(b"content-length", b"8")], bodies=[b"12345678"])

    status, _, body = response(messages)
    assert status == 200
    assert body == {"ok": True}
    assert invoked is True


def test_middleware_does_not_change_other_paths_or_methods() -> None:
    for path, method in (
        ("/v1/deployments/00000000-0000-0000-0000-000000000001/predict", "GET"),
        ("/deployments/00000000-0000-0000-0000-000000000001/api-keys", "POST"),
        ("/v1/deployments/00000000-0000-0000-0000-000000000001/activate", "POST"),
    ):
        messages, invoked = call_middleware(
            path=path,
            method=method,
            headers=[(b"content-length", b"999")],
        )
        status, _, body = response(messages)
        assert status == 200
        assert body == {"ok": True}
        assert invoked is True


def test_malformed_content_length_is_rejected_safely() -> None:
    messages, invoked = call_middleware(headers=[(b"content-length", b"eight")])

    status, _, body = response(messages)
    assert status == 400
    assert body["error"]["code"] == "invalid_content_length"
    assert invoked is False

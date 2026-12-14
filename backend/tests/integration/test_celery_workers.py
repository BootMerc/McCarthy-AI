"""Real Redis broker and dedicated worker queue smoke tests for CP3."""

from __future__ import annotations

import time
from uuid import uuid4

import pytest
from redis import Redis

from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

SMOKE_KEY_PREFIX = "mccarthy:cp3:smoke"


def test_ingest_and_training_workers_consume_their_own_queues() -> None:
    """Inspect both worker bindings and wait for one executed task on each queue."""
    from mccarthy_api.celery_app import celery_app
    from mccarthy_api.tasks.smoke import smoke_ingest, smoke_training

    settings = get_settings()
    client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    smoke_ids = {"ingest": uuid4().hex, "training": uuid4().hex}
    keys = {
        queue: f"{SMOKE_KEY_PREFIX}:{queue}:{smoke_id}" for queue, smoke_id in smoke_ids.items()
    }
    try:
        active_queues = celery_app.control.inspect(timeout=5).active_queues() or {}
        worker_bindings = {
            worker.split("@", maxsplit=1)[0]: {queue["name"] for queue in worker_queues}
            for worker, worker_queues in active_queues.items()
        }
        assert worker_bindings.get("ingest") == {"ingest"}
        assert worker_bindings.get("train") == {"training"}

        smoke_ingest.apply_async(args=(smoke_ids["ingest"],))
        smoke_training.apply_async(args=(smoke_ids["training"],))

        deadline = time.monotonic() + 30
        completed: set[str] = set()
        while time.monotonic() < deadline:
            completed = {queue for queue, key in keys.items() if client.get(key) == b"ok"}
            if completed == {"ingest", "training"}:
                break
            time.sleep(0.25)

        assert completed == {"ingest", "training"}
    finally:
        try:
            client.delete(*keys.values())
        finally:
            client.close()

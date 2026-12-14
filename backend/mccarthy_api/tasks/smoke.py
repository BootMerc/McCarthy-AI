"""Small queue smoke tasks used to verify worker routing in CP3."""

from __future__ import annotations

from redis import Redis

from mccarthy_api.celery_app import celery_task
from mccarthy_api.core.settings import get_settings

_SMOKE_KEY_PREFIX = "mccarthy:cp3:smoke"
_SMOKE_KEY_TTL_SECONDS = 60


def _record_completion(queue: str, smoke_id: str) -> None:
    """Write a short-lived acknowledgement without enabling Celery result storage."""
    if not smoke_id:
        raise ValueError("smoke_id must not be empty")

    client: Redis = Redis.from_url(get_settings().redis_url.get_secret_value())
    try:
        client.set(
            f"{_SMOKE_KEY_PREFIX}:{queue}:{smoke_id}",
            "ok",
            ex=_SMOKE_KEY_TTL_SECONDS,
        )
    finally:
        client.close()


@celery_task(name="mccarthy_api.tasks.smoke.ingest")
def smoke_ingest(smoke_id: str) -> str:
    """Confirm that the dedicated ingest worker can execute a routed task."""
    _record_completion("ingest", smoke_id)
    return "ok"


@celery_task(name="mccarthy_api.tasks.smoke.training")
def smoke_training(smoke_id: str) -> str:
    """Confirm that the dedicated training worker can execute a routed task."""
    _record_completion("training", smoke_id)
    return "ok"

"""Backing-service readiness checks."""

from __future__ import annotations

import psycopg
import redis

from mccarthy_api.core.settings import Settings


def check_dependencies(settings: Settings) -> dict[str, bool]:
    """Check PostgreSQL and Redis with short timeouts and no credential-bearing output."""
    checks = {"postgres": False, "redis": False}
    try:
        with psycopg.connect(
            settings.database_url.get_secret_value().replace(
                "postgresql+psycopg://", "postgresql://", 1
            ),
            connect_timeout=2,
        ) as connection:
            connection.execute("SELECT 1")
        checks["postgres"] = True
    except Exception:
        pass

    client: redis.Redis | None = None
    try:
        client = redis.Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        checks["redis"] = bool(client.ping())
    except Exception:
        pass
    finally:
        if client is not None:
            client.close()

    return checks

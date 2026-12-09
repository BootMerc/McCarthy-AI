"""Real PostgreSQL, Alembic and Redis integration checks for CP2."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from redis import Redis
from sqlalchemy import text

from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = REPOSITORY_ROOT / "backend" / "migrations" / "alembic.ini"
INITIAL_REVISION = "0001_initial"


def test_postgres_connectivity_and_alembic_baseline() -> None:
    """Connect to PostgreSQL, apply the baseline and compare schema metadata."""
    settings = get_settings()
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1

        config = Config(str(ALEMBIC_CONFIG))
        command.upgrade(config, "head")
        command.check(config)

        with engine.connect() as connection:
            current_revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert current_revision == INITIAL_REVISION
    finally:
        engine.dispose()


def test_redis_connectivity_persistence_and_eviction_policy() -> None:
    """Verify Redis configuration and round-trip one uniquely owned temporary key."""
    settings = get_settings()
    client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    probe_key = f"mccarthy:cp2:integration:{uuid4()}"
    probe_created = False
    try:
        assert client.ping()

        append_only = client.config_get("appendonly")
        max_memory = client.config_get("maxmemory")
        eviction_policy = client.config_get("maxmemory-policy")
        persistence = client.info(section="persistence")

        assert append_only.get("appendonly") in ("yes", "1")
        assert int(max_memory["maxmemory"]) == 192 * 1024 * 1024
        assert eviction_policy.get("maxmemory-policy") == "noeviction"
        assert persistence.get("aof_enabled") == 1

        probe_created = bool(client.set(probe_key, "cp2-ok", ex=30))
        assert probe_created
        assert client.get(probe_key) == b"cp2-ok"
    finally:
        try:
            if probe_created:
                client.delete(probe_key)
        finally:
            client.close()

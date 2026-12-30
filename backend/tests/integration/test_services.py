"""Real PostgreSQL, Alembic and Redis integration checks."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from redis import Redis
from sqlalchemy import inspect, text

from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = REPOSITORY_ROOT / "backend" / "migrations" / "alembic.ini"
DEPLOYMENT_API_KEYS_REVISION = "0009_deployment_api_keys"


def test_postgres_connectivity_and_dataset_migration() -> None:
    """Connect to PostgreSQL, apply all migrations and compare the current domain schema."""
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
        assert current_revision == DEPLOYMENT_API_KEYS_REVISION

        with engine.connect() as connection:
            tables = set(connection.dialect.get_table_names(connection))
        assert {
            "users",
            "user_sessions",
            "datasets",
            "dataset_versions",
            "ingestion_jobs",
            "training_jobs",
            "training_job_logs",
            "storage_deletions",
            "models",
            "model_versions",
            "deployments",
            "deployment_api_keys",
            "deployment_api_key_events",
            "alembic_version",
        } <= tables
    finally:
        engine.dispose()


def test_domain_migrations_can_upgrade_downgrade_and_upgrade_in_temporary_schema() -> None:
    """Exercise the migration lifecycle without changing the database's public schema."""
    settings = get_settings()
    engine = create_database_engine(settings)
    schema_name = f"p6cp3_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))
            try:
                connection.execute(text(f'SET LOCAL search_path TO "{schema_name}"'))
                config = Config(str(ALEMBIC_CONFIG))
                config.attributes["connection"] = connection

                command.upgrade(config, "head")
                command.check(config)
                tables = set(inspect(connection).get_table_names(schema=schema_name))
                assert {
                    "users",
                    "user_sessions",
                    "datasets",
                    "dataset_versions",
                    "ingestion_jobs",
                    "training_jobs",
                    "training_job_logs",
                    "storage_deletions",
                    "models",
                    "model_versions",
                    "deployments",
                    "deployment_api_keys",
                    "deployment_api_key_events",
                    "alembic_version",
                } <= tables

                command.downgrade(config, "0001_initial")
                tables = set(inspect(connection).get_table_names(schema=schema_name))
                assert "users" not in tables
                assert "user_sessions" not in tables
                assert "datasets" not in tables
                assert "dataset_versions" not in tables
                assert "ingestion_jobs" not in tables
                assert "training_jobs" not in tables
                assert "training_job_logs" not in tables
                assert "storage_deletions" not in tables
                assert "models" not in tables
                assert "model_versions" not in tables
                assert "deployments" not in tables
                assert "deployment_api_keys" not in tables
                assert "deployment_api_key_events" not in tables

                command.upgrade(config, "head")
                command.check(config)
                tables = set(inspect(connection).get_table_names(schema=schema_name))
                assert {
                    "users",
                    "user_sessions",
                    "datasets",
                    "dataset_versions",
                    "ingestion_jobs",
                    "training_jobs",
                    "training_job_logs",
                    "storage_deletions",
                    "models",
                    "model_versions",
                    "deployments",
                    "deployment_api_keys",
                    "deployment_api_key_events",
                    "alembic_version",
                } <= tables
            finally:
                connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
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

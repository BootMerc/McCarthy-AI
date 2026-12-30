"""Alembic configuration and the initial migration baseline."""

from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_DIR = REPOSITORY_ROOT / "backend" / "migrations"
INITIAL_REVISION = "0001_initial"
ACCOUNTS_REVISION = "0002_accounts_sessions"
MODEL_REGISTRY_REVISION = "0007_model_registry"
DEPLOYMENTS_REVISION = "0008_deployments"
DEPLOYMENT_API_KEYS_REVISION = "0009_deployment_api_keys"


def test_alembic_scripts_live_in_the_approved_backend_migrations_directory() -> None:
    config = Config(str(MIGRATIONS_DIR / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)

    assert Path(scripts.dir).resolve() == MIGRATIONS_DIR.resolve()
    assert (MIGRATIONS_DIR / "env.py").is_file()
    assert (MIGRATIONS_DIR / "versions" / f"{INITIAL_REVISION}.py").is_file()


def test_initial_revision_is_the_single_root_migration() -> None:
    config = Config(str(MIGRATIONS_DIR / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_bases() == [INITIAL_REVISION]
    revision = scripts.get_revision(INITIAL_REVISION)
    assert revision is not None
    assert revision.down_revision is None


def test_accounts_revision_follows_the_initial_baseline() -> None:
    config = Config(str(MIGRATIONS_DIR / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)

    revision = scripts.get_revision(ACCOUNTS_REVISION)
    assert revision is not None
    assert revision.down_revision == INITIAL_REVISION


def test_deployment_api_keys_revision_follows_deployments_and_is_the_only_head() -> None:
    config = Config(str(MIGRATIONS_DIR / "alembic.ini"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == [DEPLOYMENT_API_KEYS_REVISION]
    revision = scripts.get_revision(DEPLOYMENT_API_KEYS_REVISION)
    assert revision is not None
    assert revision.down_revision == DEPLOYMENTS_REVISION

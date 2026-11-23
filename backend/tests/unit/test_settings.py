"""Settings and limits: approved defaults, environment overrides, startup validation (ADR-0009)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.core.settings import DEFAULT_SECRET_KEY, Settings, get_settings, parse_memory_mb

REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_FILE = REPO_ROOT / ".env.example"
DATABASE_URL = "postgresql+psycopg://app_user:db-password-123@localhost:5432/app_db"
REDIS_URL = "redis://localhost:6379/0"

# Approved defaults (ADR-0009). Memory values are sized for a Docker VM of about 9.7 GiB.
APPROVED_DEFAULTS: dict[str, Any] = {
    "max_upload_mb": 50,
    "max_dataset_rows": 1_000_000,
    "max_dataset_columns": 1_000,
    "max_categories_per_feature": 100,
    "max_generated_features": 5_000,
    "memory_safety_factor": 3.0,
    "training_time_limit_s": 1800,
    "max_running_jobs_per_user": 1,
    "max_queued_jobs_per_user": 3,
    "max_queued_training_jobs": 20,
    "max_queued_ingest_jobs": 20,
    "train_worker_concurrency": 1,
    "ingest_worker_concurrency": 2,
    "train_n_jobs": 2,
    "train_memory_budget_mb": 2560,
    "ingest_memory_budget_mb": 1024,
    "train_worker_mem_limit": "4g",
    "ingest_worker_mem_limit": "1536m",
    "api_mem_limit": "1g",
    "storage_min_free_mb": 1024,
    "user_storage_quota_mb": 2048,
    "session_idle_timeout_minutes": 480,
    "session_absolute_timeout_hours": 168,
    "inference_max_concurrency": 4,
    "inference_max_concurrency_per_deployment": 2,
    "inference_queue_wait_ms": 250,
    "inference_max_body_bytes": 65_536,
    "inference_max_string_len": 256,
    "inference_load_timeout_s": 10,
    "inference_timeout_s": 5,
    "inference_cache_max_models": 8,
    "inference_cache_max_mb": 256,
    "inference_cache_size_factor": 3.0,
    "api_key_rotation_grace_hours": 24,
    "api_keys_max_per_deployment": 5,
    "prediction_log_retention_days": 30,
}

# Integer limits that must be strictly positive. The rotation grace period may be 0,
# which revokes the old key immediately.
POSITIVE_INTEGER_LIMITS = sorted(
    name
    for name, value in APPROVED_DEFAULTS.items()
    if isinstance(value, int) and name != "api_key_rotation_grace_hours"
)
FACTOR_LIMITS = ["memory_safety_factor", "inference_cache_size_factor"]


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove real settings from the environment and reset the cached instance."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    get_settings.cache_clear()


def make(**overrides: Any) -> Settings:
    """Build settings from explicit values only: no .env file, no real environment."""
    values: dict[str, Any] = {"database_url": DATABASE_URL, "redis_url": REDIS_URL}
    values.update(overrides)
    return Settings(_env_file=None, **values)


def set_required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)


# --- defaults and environment configurability -------------------------------------------


def test_defaults_match_the_approved_values() -> None:
    settings = make()
    for name, expected in APPROVED_DEFAULTS.items():
        assert getattr(settings, name) == expected, name


@pytest.mark.parametrize("name", POSITIVE_INTEGER_LIMITS)
def test_every_integer_limit_is_configurable_through_the_environment(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_required_environment(monkeypatch)
    monkeypatch.setenv(name.upper(), str(APPROVED_DEFAULTS[name] + 1))
    settings = Settings(_env_file=None)
    assert getattr(settings, name) == APPROVED_DEFAULTS[name] + 1


def test_factor_and_memory_limits_are_configurable_through_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required_environment(monkeypatch)
    monkeypatch.setenv("MEMORY_SAFETY_FACTOR", "4.5")
    monkeypatch.setenv("INFERENCE_CACHE_SIZE_FACTOR", "2")
    monkeypatch.setenv("TRAIN_WORKER_MEM_LIMIT", "5g")
    monkeypatch.setenv("INGEST_WORKER_MEM_LIMIT", "2g")
    monkeypatch.setenv("API_MEM_LIMIT", "2g")
    monkeypatch.setenv("API_KEY_ROTATION_GRACE_HOURS", "0")
    settings = Settings(_env_file=None)
    assert settings.memory_safety_factor == 4.5
    assert settings.inference_cache_size_factor == 2.0
    assert (settings.train_worker_mem_limit, settings.ingest_worker_mem_limit) == ("5g", "2g")
    assert settings.api_mem_limit == "2g"
    assert settings.api_key_rotation_grace_hours == 0


# --- individual limits ------------------------------------------------------------------


@pytest.mark.parametrize("name", POSITIVE_INTEGER_LIMITS)
@pytest.mark.parametrize("bad_value", [0, -1])
def test_non_positive_limits_are_rejected(name: str, bad_value: int) -> None:
    with pytest.raises(ValidationError, match="greater than 0"):
        make(**{name: bad_value})


@pytest.mark.parametrize("name", FACTOR_LIMITS)
def test_safety_factors_below_one_are_rejected(name: str) -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 1"):
        make(**{name: 0.5})


def test_a_negative_rotation_grace_period_is_rejected() -> None:
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        make(api_key_rotation_grace_hours=-1)


@pytest.mark.parametrize(
    "name", ["api_mem_limit", "ingest_worker_mem_limit", "train_worker_mem_limit"]
)
@pytest.mark.parametrize("bad_value", ["", "lots", "-1g", "0m"])
def test_invalid_container_memory_limits_are_rejected(name: str, bad_value: str) -> None:
    with pytest.raises(ValidationError):
        make(**{name: bad_value})


# --- cross-field rules: an inconsistent configuration refuses to boot --------------------


@pytest.mark.parametrize(
    ("budget_field", "budget", "limit_field", "limit", "message"),
    [
        (
            "train_memory_budget_mb",
            2048,
            "train_worker_mem_limit",
            "1g",
            "TRAIN_MEMORY_BUDGET_MB=2048 exceeds TRAIN_WORKER_MEM_LIMIT=1g",
        ),
        (
            "ingest_memory_budget_mb",
            1024,
            "ingest_worker_mem_limit",
            "512m",
            "INGEST_MEMORY_BUDGET_MB=1024 exceeds INGEST_WORKER_MEM_LIMIT=512m",
        ),
        (
            "inference_cache_max_mb",
            256,
            "api_mem_limit",
            "128m",
            "INFERENCE_CACHE_MAX_MB=256 exceeds API_MEM_LIMIT=128m",
        ),
    ],
)
def test_a_memory_budget_above_its_container_limit_refuses_to_boot(
    budget_field: str, budget: int, limit_field: str, limit: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        make(**{budget_field: budget, limit_field: limit})


def test_a_memory_budget_equal_to_its_container_limit_is_allowed() -> None:
    settings = make(train_memory_budget_mb=1024, train_worker_mem_limit="1g")
    assert settings.train_memory_budget_mb == 1024


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            {"inference_max_concurrency": 2, "inference_max_concurrency_per_deployment": 3},
            "INFERENCE_MAX_CONCURRENCY_PER_DEPLOYMENT must not exceed",
        ),
        (
            {"max_categories_per_feature": 200, "max_generated_features": 100},
            "MAX_GENERATED_FEATURES must be at least",
        ),
        (
            {"max_queued_jobs_per_user": 50, "max_queued_training_jobs": 20},
            "MAX_QUEUED_JOBS_PER_USER must not exceed",
        ),
        (
            {"session_idle_timeout_minutes": 10_081},
            "SESSION_IDLE_TIMEOUT_MINUTES must not exceed",
        ),
    ],
)
def test_inconsistent_limits_refuse_to_boot(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        make(**overrides)


def test_every_problem_is_reported_at_once() -> None:
    with pytest.raises(ValidationError) as caught:
        make(
            inference_max_concurrency=1,
            inference_max_concurrency_per_deployment=2,
            max_queued_jobs_per_user=50,
        )
    text = str(caught.value)
    assert "INFERENCE_MAX_CONCURRENCY_PER_DEPLOYMENT" in text
    assert "MAX_QUEUED_JOBS_PER_USER" in text


# --- production rules -------------------------------------------------------------------


def test_development_accepts_the_placeholder_secret() -> None:
    assert make().secret_key.get_secret_value() == DEFAULT_SECRET_KEY


@pytest.mark.parametrize("secret", [DEFAULT_SECRET_KEY, "too-short"])
def test_production_rejects_a_default_or_short_secret(secret: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make(app_env="production", secret_key=secret, session_cookie_secure=True)


def test_production_requires_secure_cookies() -> None:
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        make(app_env="production", secret_key="k" * 40)


def test_production_accepts_a_strong_secret_and_secure_cookies() -> None:
    settings = make(app_env="production", secret_key="k" * 40, session_cookie_secure=True)
    assert settings.is_production


# --- connection strings, CORS and logging -----------------------------------------------


def test_database_and_redis_urls_are_required() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None, redis_url=REDIS_URL)
    with pytest.raises(ValidationError, match="redis_url"):
        Settings(_env_file=None, database_url=DATABASE_URL)


@pytest.mark.parametrize(
    "url",
    ["sqlite:///local.db", "postgresql://u:p@h/db", "postgresql+asyncpg://u:p@h/db"],
)
def test_only_the_synchronous_psycopg_driver_is_accepted(url: str) -> None:
    with pytest.raises(ValidationError, match="psycopg"):
        make(database_url=url)


def test_redis_url_must_use_a_redis_scheme() -> None:
    with pytest.raises(ValidationError, match="REDIS_URL"):
        make(redis_url="http://localhost:6379")
    assert make(redis_url="rediss://cache.example:6380/1").redis_url


def test_cors_origins_accept_a_comma_separated_list() -> None:
    settings = make(cors_allowed_origins="http://a.test, http://b.test ,")
    assert settings.cors_allowed_origins == ["http://a.test", "http://b.test"]


def test_cors_wildcard_is_rejected() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        make(cors_allowed_origins="*")


def test_log_level_is_case_insensitive() -> None:
    assert make(log_level="debug").log_level == "DEBUG"


def test_secrets_never_appear_in_the_text_form() -> None:
    settings = make(secret_key="s3cret-value-that-must-not-leak-0123456789")
    text = repr(settings) + str(settings)
    assert "db-password-123" not in text
    assert "s3cret-value" not in text


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env file in this directory
    set_required_environment(monkeypatch)
    first = get_settings()
    assert get_settings() is first


# --- container memory sizes -------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected_mib"),
    [
        ("4g", 4096.0),
        ("1536m", 1536.0),
        ("256M", 256.0),
        ("512mb", 512.0),
        ("2GiB", 2048.0),
        ("1024k", 1.0),
        ("1048576", 1.0),
    ],
)
def test_parse_memory_mb(raw: str, expected_mib: float) -> None:
    assert parse_memory_mb(raw) == pytest.approx(expected_mib)


@pytest.mark.parametrize("raw", ["", "g", "lots", "-1g", "1.5.2m", "12 parsecs"])
def test_parse_memory_mb_rejects_invalid_sizes(raw: str) -> None:
    with pytest.raises(ValueError, match="invalid memory size"):
        parse_memory_mb(raw)


# --- .env.example stays complete and truthful --------------------------------------------


def example_values() -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in EXAMPLE_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def test_env_example_lists_every_setting() -> None:
    documented = {key.lower() for key in example_values()}
    missing = sorted(set(Settings.model_fields) - documented)
    assert not missing, f"missing from .env.example: {missing}"


def test_env_example_loads_and_equals_the_defaults() -> None:
    from_example = Settings(_env_file=EXAMPLE_FILE)
    defaults = make(database_url=from_example.database_url, redis_url=from_example.redis_url)
    assert from_example.model_dump() == defaults.model_dump()

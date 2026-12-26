"""Settings and limits: approved defaults, environment overrides, startup validation (ADR-0009)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from mccarthy_api.core.settings import (
    DEFAULT_API_KEY_PEPPER,
    DEFAULT_AUTH_RATE_LIMIT_PEPPER,
    DEFAULT_SECRET_KEY,
    Settings,
    get_settings,
    parse_memory_mb,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_FILE = REPO_ROOT / ".env.example"
DATABASE_URL = "postgresql+psycopg://app_user:db-password-123@localhost:5432/app_db"
REDIS_URL = "redis://localhost:6379/0"
STRONG_SECRET = "s" * 40
STRONG_PEPPER = "p" * 40
STRONG_AUTH_PEPPER = "a" * 40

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
    "ingest_max_attempts": 3,
    "ingest_heartbeat_interval_seconds": 15,
    "ingest_stale_after_seconds": 120,
    "ingest_dispatch_interval_seconds": 15,
    "ingest_dispatch_grace_seconds": 60,
    "training_max_attempts": 3,
    "training_heartbeat_interval_seconds": 15,
    "training_stale_after_seconds": 120,
    "training_dispatch_interval_seconds": 15,
    "training_dispatch_grace_seconds": 60,
    "train_n_jobs": 2,
    "train_memory_budget_mb": 2560,
    "ingest_memory_budget_mb": 1024,
    "train_worker_mem_limit": "4g",
    "ingest_worker_mem_limit": "1536m",
    "api_mem_limit": "1g",
    "storage_min_free_mb": 1024,
    "user_storage_quota_mb": 2048,
    "session_idle_timeout_minutes": 480,
    "session_remembered_idle_timeout_minutes": 21_600,
    "session_absolute_timeout_hours": 360,
    "anonymous_session_idle_timeout_minutes": 30,
    "anonymous_session_absolute_timeout_minutes": 120,
    "session_activity_write_interval_seconds": 300,
    "login_email_failure_limit": 5,
    "login_email_window_minutes": 15,
    "login_ip_failure_limit": 20,
    "login_ip_window_minutes": 15,
    "login_ip_cooldown_minutes": 15,
    "login_progressive_backoff_base_seconds": 1,
    "login_progressive_backoff_max_seconds": 30,
    "registration_ip_attempt_limit": 5,
    "registration_ip_window_minutes": 60,
    "registration_email_attempt_limit": 3,
    "registration_email_window_minutes": 60,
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

# (budget field, container limit field, limit, exactly 80% of that limit in MiB)
MEMORY_BUDGET_CASES = [
    ("train_memory_budget_mb", "train_worker_mem_limit", "5g", 4096),
    ("ingest_memory_budget_mb", "ingest_worker_mem_limit", "2560m", 2048),
    ("inference_cache_max_mb", "api_mem_limit", "1280m", 1024),
]
BUDGET_CASES = pytest.mark.parametrize(
    ("budget_field", "limit_field", "limit", "eighty_percent"), MEMORY_BUDGET_CASES
)


@pytest.fixture(autouse=True)
def _isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove real settings from the environment and reset the cached instance."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    get_settings.cache_clear()


def make(**overrides: Any) -> Settings:
    """Build settings from explicit values only: no .env file, no real environment."""
    values: dict[str, Any] = {
        "app_env": "development",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def make_production(**overrides: Any) -> Settings:
    """Build valid production settings, then apply overrides."""
    values: dict[str, Any] = {
        "app_env": "production",
        "secret_key": STRONG_SECRET,
        "api_key_pepper": STRONG_PEPPER,
        "auth_rate_limit_pepper": STRONG_AUTH_PEPPER,
        "session_cookie_secure": True,
    }
    values.update(overrides)
    return make(**values)


def set_required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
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
    if name == "session_remembered_idle_timeout_minutes":
        monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_HOURS", "400")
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


# --- memory budgets: at most 80% of the container limit, 20% headroom ---------------------


@BUDGET_CASES
def test_a_budget_of_exactly_80_percent_of_its_limit_is_allowed(
    budget_field: str, limit_field: str, limit: str, eighty_percent: int
) -> None:
    settings = make(**{budget_field: eighty_percent, limit_field: limit})
    assert getattr(settings, budget_field) == eighty_percent


@BUDGET_CASES
def test_a_budget_just_above_80_percent_refuses_to_boot(
    budget_field: str, limit_field: str, limit: str, eighty_percent: int
) -> None:
    message = (
        f"{budget_field.upper()}={eighty_percent + 1} exceeds 80% of {limit_field.upper()}={limit}"
    )
    with pytest.raises(ValidationError, match=message):
        make(**{budget_field: eighty_percent + 1, limit_field: limit})


@BUDGET_CASES
def test_a_budget_equal_to_the_limit_refuses_to_boot(
    budget_field: str, limit_field: str, limit: str, eighty_percent: int
) -> None:
    limit_mib = int(parse_memory_mb(limit))
    with pytest.raises(ValidationError, match="exceeds 80% of"):
        make(**{budget_field: limit_mib, limit_field: limit})


def test_the_default_budgets_leave_at_least_20_percent_headroom() -> None:
    settings = make()
    for budget_field, limit_field, _, _ in MEMORY_BUDGET_CASES:
        budget_mib = getattr(settings, budget_field)
        limit_mib = parse_memory_mb(getattr(settings, limit_field))
        assert budget_mib <= 0.8 * limit_mib, budget_field


# --- cross-field rules: an inconsistent configuration refuses to boot --------------------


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
            {"session_idle_timeout_minutes": 21_601},
            "SESSION_IDLE_TIMEOUT_MINUTES must not exceed",
        ),
        (
            {"session_remembered_idle_timeout_minutes": 21_601},
            "SESSION_REMEMBERED_IDLE_TIMEOUT_MINUTES must not exceed",
        ),
        (
            {"anonymous_session_idle_timeout_minutes": 121},
            "ANONYMOUS_SESSION_IDLE_TIMEOUT_MINUTES must not exceed",
        ),
        (
            {"login_progressive_backoff_base_seconds": 31},
            "LOGIN_PROGRESSIVE_BACKOFF_BASE_SECONDS must not exceed",
        ),
        (
            {"ingest_heartbeat_interval_seconds": 60, "ingest_stale_after_seconds": 120},
            "INGEST_STALE_AFTER_SECONDS must exceed twice",
        ),
        (
            {"ingest_dispatch_interval_seconds": 30, "ingest_dispatch_grace_seconds": 15},
            "INGEST_DISPATCH_GRACE_SECONDS must be at least",
        ),
        (
            {
                "training_heartbeat_interval_seconds": 60,
                "training_stale_after_seconds": 120,
            },
            "TRAINING_STALE_AFTER_SECONDS must exceed twice",
        ),
        (
            {"training_dispatch_interval_seconds": 30, "training_dispatch_grace_seconds": 15},
            "TRAINING_DISPATCH_GRACE_SECONDS must be at least",
        ),
    ],
)
def test_inconsistent_limits_refuse_to_boot(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        make(**overrides)


def test_every_cross_field_problem_is_reported_at_once() -> None:
    with pytest.raises(ValidationError) as caught:
        make(
            inference_max_concurrency=1,
            inference_max_concurrency_per_deployment=2,
            max_queued_jobs_per_user=50,
        )
    text = str(caught.value)
    assert "INFERENCE_MAX_CONCURRENCY_PER_DEPLOYMENT" in text
    assert "MAX_QUEUED_JOBS_PER_USER" in text


def test_field_errors_are_reported_before_the_cross_field_rules_run() -> None:
    with pytest.raises(ValidationError) as caught:
        make(max_upload_mb=0, max_queued_jobs_per_user=50)
    text = str(caught.value)
    assert "max_upload_mb" in text
    assert "MAX_QUEUED_JOBS_PER_USER" not in text


# --- inference timeouts: separate phases -------------------------------------------------


def test_the_load_and_prediction_deadlines_are_independent() -> None:
    settings = make(inference_load_timeout_s=20, inference_timeout_s=5)
    assert (settings.inference_load_timeout_s, settings.inference_timeout_s) == (20, 5)


def test_the_maximum_request_duration_follows_from_the_three_phases() -> None:
    settings = make()
    assert settings.inference_max_warm_request_seconds == pytest.approx(5.25)
    assert settings.inference_max_cold_request_seconds == pytest.approx(15.25)
    custom = make(inference_queue_wait_ms=500, inference_load_timeout_s=20, inference_timeout_s=8)
    assert custom.inference_max_warm_request_seconds == pytest.approx(8.5)
    assert custom.inference_max_cold_request_seconds == pytest.approx(28.5)


@pytest.mark.parametrize(
    "name", ["inference_queue_wait_ms", "inference_load_timeout_s", "inference_timeout_s"]
)
def test_every_inference_deadline_must_be_positive(name: str) -> None:
    with pytest.raises(ValidationError, match="greater than 0"):
        make(**{name: 0})


# --- APP_ENV is required ----------------------------------------------------------------


def test_app_env_is_required() -> None:
    with pytest.raises(ValidationError, match="app_env"):
        Settings(_env_file=None, database_url=DATABASE_URL, redis_url=REDIS_URL)


def test_app_env_is_required_in_the_environment_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
    monkeypatch.setenv("REDIS_URL", REDIS_URL)
    with pytest.raises(ValidationError, match="app_env"):
        Settings(_env_file=None)


@pytest.mark.parametrize("value", ["staging", "prod", ""])
def test_app_env_rejects_unknown_environments(value: str) -> None:
    with pytest.raises(ValidationError, match="app_env"):
        make(app_env=value)


@pytest.mark.parametrize("value", ["development", "test"])
def test_non_production_environments_accept_the_placeholder_secrets(value: str) -> None:
    settings = make(app_env=value)
    assert not settings.is_production


# --- secrets and production rules -------------------------------------------------------


def test_the_placeholders_are_different_values() -> None:
    assert len({DEFAULT_SECRET_KEY, DEFAULT_API_KEY_PEPPER, DEFAULT_AUTH_RATE_LIMIT_PEPPER}) == 3


def test_development_accepts_the_placeholder_secrets() -> None:
    settings = make()
    assert settings.secret_key.get_secret_value() == DEFAULT_SECRET_KEY
    assert settings.api_key_pepper.get_secret_value() == DEFAULT_API_KEY_PEPPER
    assert settings.auth_rate_limit_pepper.get_secret_value() == DEFAULT_AUTH_RATE_LIMIT_PEPPER


def test_the_secret_key_and_the_pepper_must_differ() -> None:
    with pytest.raises(ValidationError, match="must be different values"):
        make(secret_key=STRONG_SECRET, api_key_pepper=STRONG_SECRET)


def test_the_secret_key_and_the_pepper_must_differ_in_production_too() -> None:
    with pytest.raises(ValidationError, match="must be different values"):
        make_production(api_key_pepper=STRONG_SECRET)


def test_auth_rate_limit_pepper_must_differ_from_both_other_secrets() -> None:
    with pytest.raises(ValidationError, match="must be different values"):
        make(secret_key=STRONG_SECRET, auth_rate_limit_pepper=STRONG_SECRET)
    with pytest.raises(ValidationError, match="must be different values"):
        make(api_key_pepper=STRONG_PEPPER, auth_rate_limit_pepper=STRONG_PEPPER)


@pytest.mark.parametrize(
    ("field_name", "weak_value"),
    [
        ("secret_key", DEFAULT_SECRET_KEY),
        ("secret_key", "too-short"),
        ("api_key_pepper", DEFAULT_API_KEY_PEPPER),
        ("api_key_pepper", "too-short"),
        ("auth_rate_limit_pepper", DEFAULT_AUTH_RATE_LIMIT_PEPPER),
        ("auth_rate_limit_pepper", "too-short"),
    ],
)
def test_production_rejects_a_placeholder_or_short_secret(field_name: str, weak_value: str) -> None:
    with pytest.raises(ValidationError, match=field_name.upper()):
        make_production(**{field_name: weak_value})


def test_production_requires_secure_cookies() -> None:
    with pytest.raises(ValidationError, match="SESSION_COOKIE_SECURE"):
        make_production(session_cookie_secure=False)


def test_production_accepts_strong_distinct_secrets_and_secure_cookies() -> None:
    assert make_production().is_production


def test_the_secret_checks_are_a_guard_rail_not_a_randomness_test() -> None:
    # Length and placeholder checks cannot prove cryptographic randomness (ADR-0009).
    assert make_production(secret_key="z" * 40).is_production


# --- connection strings, CORS and logging -----------------------------------------------


def test_database_and_redis_urls_are_required() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None, app_env="development", redis_url=REDIS_URL)
    with pytest.raises(ValidationError, match="redis_url"):
        Settings(_env_file=None, app_env="development", database_url=DATABASE_URL)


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


def test_trusted_proxy_cidrs_are_parsed_and_canonicalized() -> None:
    settings = make(trusted_proxy_cidrs="127.0.0.1, 10.0.0.7/8, 2001:db8::1/64")
    assert settings.trusted_proxy_cidrs == ["127.0.0.1/32", "10.0.0.0/8", "2001:db8::/64"]


def test_invalid_trusted_proxy_cidr_is_rejected() -> None:
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_CIDRS"):
        make(trusted_proxy_cidrs="127.0.0.1,not-a-network")


def test_log_level_is_case_insensitive() -> None:
    assert make(log_level="debug").log_level == "DEBUG"


def test_secrets_never_appear_in_the_text_form() -> None:
    settings = make(
        secret_key="s3cret-value-that-must-not-leak-0123456789",
        api_key_pepper="pepper-value-that-must-not-leak-0123456789",
        auth_rate_limit_pepper="auth-pepper-that-must-not-leak-0123456789",
    )
    text = repr(settings) + str(settings)
    for leaked in (
        "db-password-123",
        "s3cret-value",
        "pepper-value",
        "auth-pepper-that-must-not-leak",
    ):
        assert leaked not in text


def test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env file in this directory
    set_required_environment(monkeypatch)
    first = get_settings()
    assert get_settings() is first


# --- memory sizes (binary units, as Docker reads them) -----------------------------------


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

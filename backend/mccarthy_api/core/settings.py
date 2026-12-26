"""Application settings and resource limits (ADR-0009).

Every limit is an environment variable, so it can be tuned without code changes.
Settings are validated the first time they are loaded with ``get_settings()``. Field
errors (types and ranges) are reported together by Pydantic. The cross-field rules run
only when every field is valid, and are then reported together in a single error.

Units: every ``*_MB`` setting is in mebibytes (MiB, 1,048,576 bytes). Docker memory
strings are binary as well: ``m`` is MiB and ``g`` is GiB (1,024 MiB), as Docker reads them.
"""

from __future__ import annotations

import re
from functools import lru_cache
from ipaddress import ip_network
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-me-in-production"
DEFAULT_API_KEY_PEPPER = "change-me-too-in-production"
DEFAULT_AUTH_RATE_LIMIT_PEPPER = "change-me-for-auth-rate-limits"
MIN_PRODUCTION_SECRET_LENGTH = 32
# A memory budget may use at most this share of its container limit. The remaining 20% is
# headroom for the interpreter, loaded libraries and allocator overhead.
MAX_MEMORY_BUDGET_PERCENT = 80

_MEMORY_PATTERN = re.compile(
    r"^(?P<number>\d+(?:\.\d+)?)(?P<unit>[kmg]?)(?:i?b)?$",
    re.IGNORECASE,
)
_MIB_PER_UNIT = {"": 1 / (1024 * 1024), "k": 1 / 1024, "m": 1.0, "g": 1024.0}


def parse_memory_mb(value: str) -> float:
    """Convert a Docker-style memory size such as "4g" or "1536m" to MiB.

    Units are binary, as in Docker: k is KiB, m is MiB and g is GiB. A bare number is
    bytes. Raises ValueError for anything else.
    """
    match = _MEMORY_PATTERN.match(value.strip())
    if match is None:
        raise ValueError(
            f"invalid memory size {value!r}: use a number with an optional k, m or g suffix"
        )
    return float(match["number"]) * _MIB_PER_UNIT[match["unit"].lower()]


class Settings(BaseSettings):
    """All runtime configuration. Field names map to upper-case environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- application ---
    # Required, with no default: a missing value must never silently switch the
    # production checks off.
    app_env: Literal["development", "test", "production"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    # HMAC key for CSRF tokens (ADR-0001). It does not sign session cookies and does not
    # hash API keys. Rotating it only invalidates open CSRF tokens.
    secret_key: SecretStr = SecretStr(DEFAULT_SECRET_KEY)
    # Keys the HMAC that hashes API keys (ADR-0002). Rotating it invalidates every API key.
    api_key_pepper: SecretStr = SecretStr(DEFAULT_API_KEY_PEPPER)
    # HMAC key for pseudonymizing email identifiers in Redis auth rate-limit keys.
    auth_rate_limit_pepper: SecretStr = SecretStr(DEFAULT_AUTH_RATE_LIMIT_PEPPER)
    trusted_proxy_cidrs: Annotated[list[str], NoDecode] = Field(default_factory=list)
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # --- backing services (required: no credentials live in the source) ---
    database_url: SecretStr
    redis_url: SecretStr

    # --- storage ---
    storage_root: Path = Path("./storage")
    storage_min_free_mb: int = Field(default=1024, gt=0)
    user_storage_quota_mb: int = Field(default=2048, gt=0)

    # --- sessions (ADR-0001) ---
    session_idle_timeout_minutes: int = Field(default=480, gt=0)
    session_remembered_idle_timeout_minutes: int = Field(default=21_600, gt=0)
    session_absolute_timeout_hours: int = Field(default=360, gt=0)
    anonymous_session_idle_timeout_minutes: int = Field(default=30, gt=0)
    anonymous_session_absolute_timeout_minutes: int = Field(default=120, gt=0)
    session_activity_write_interval_seconds: int = Field(default=300, gt=0)
    session_cookie_secure: bool = False

    # --- authentication rate limits (ADR-0001, ADR-0009) ---
    login_email_failure_limit: int = Field(default=5, gt=0)
    login_email_window_minutes: int = Field(default=15, gt=0)
    login_ip_failure_limit: int = Field(default=20, gt=0)
    login_ip_window_minutes: int = Field(default=15, gt=0)
    login_ip_cooldown_minutes: int = Field(default=15, gt=0)
    login_progressive_backoff_base_seconds: int = Field(default=1, gt=0)
    login_progressive_backoff_max_seconds: int = Field(default=30, gt=0)
    registration_ip_attempt_limit: int = Field(default=5, gt=0)
    registration_ip_window_minutes: int = Field(default=60, gt=0)
    registration_email_attempt_limit: int = Field(default=3, gt=0)
    registration_email_window_minutes: int = Field(default=60, gt=0)

    # --- dataset limits (ADR-0009) ---
    max_upload_mb: int = Field(default=50, gt=0)
    max_dataset_rows: int = Field(default=1_000_000, gt=0)
    max_dataset_columns: int = Field(default=1_000, gt=0)
    max_categories_per_feature: int = Field(default=100, gt=0)
    max_generated_features: int = Field(default=5_000, gt=0)

    # --- training, queues and workers ---
    training_time_limit_s: int = Field(default=1800, gt=0)
    max_running_jobs_per_user: int = Field(default=1, gt=0)
    max_queued_jobs_per_user: int = Field(default=3, gt=0)
    max_queued_training_jobs: int = Field(default=20, gt=0)
    max_queued_ingest_jobs: int = Field(default=20, gt=0)
    train_worker_concurrency: int = Field(default=1, gt=0)
    ingest_worker_concurrency: int = Field(default=2, gt=0)
    ingest_max_attempts: int = Field(default=3, gt=0, le=10)
    ingest_heartbeat_interval_seconds: int = Field(default=15, gt=0, le=300)
    ingest_stale_after_seconds: int = Field(default=120, gt=0, le=3600)
    ingest_dispatch_interval_seconds: int = Field(default=15, gt=0, le=300)
    ingest_dispatch_grace_seconds: int = Field(default=60, gt=0, le=3600)
    training_max_attempts: int = Field(default=3, gt=0, le=10)
    training_heartbeat_interval_seconds: int = Field(default=15, gt=0, le=300)
    training_stale_after_seconds: int = Field(default=120, gt=0, le=3600)
    training_dispatch_interval_seconds: int = Field(default=15, gt=0, le=300)
    training_dispatch_grace_seconds: int = Field(default=60, gt=0, le=3600)
    train_n_jobs: int = Field(default=2, gt=0)

    # --- memory protection (budgets in MiB, container limits in Docker format) ---
    memory_safety_factor: float = Field(default=3.0, ge=1.0)
    train_memory_budget_mb: int = Field(default=2560, gt=0)
    ingest_memory_budget_mb: int = Field(default=1024, gt=0)
    api_mem_limit: str = "1g"
    ingest_worker_mem_limit: str = "1536m"
    train_worker_mem_limit: str = "4g"

    # --- inference guardrails (ADR-0002) ---
    inference_max_concurrency: int = Field(default=4, gt=0)
    inference_max_concurrency_per_deployment: int = Field(default=2, gt=0)
    inference_queue_wait_ms: int = Field(default=250, gt=0)
    inference_max_body_bytes: int = Field(default=65_536, gt=0)
    inference_max_string_len: int = Field(default=256, gt=0)
    # Deadline for loading the artifact (cache miss only).
    inference_load_timeout_s: int = Field(default=10, gt=0)
    # Deadline for running the prediction after a successful load.
    inference_timeout_s: int = Field(default=5, gt=0)
    inference_cache_max_models: int = Field(default=8, gt=0)
    inference_cache_max_mb: int = Field(default=256, gt=0)
    inference_cache_size_factor: float = Field(default=3.0, ge=1.0)

    # --- API keys and prediction logs ---
    api_key_rotation_grace_hours: int = Field(default=24, ge=0)
    # Counts active keys and keys still inside their rotation grace period.
    api_keys_max_per_deployment: int = Field(default=5, gt=0)
    prediction_log_retention_days: int = Field(default=30, gt=0)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("trusted_proxy_cidrs", mode="before")
    @classmethod
    def _parse_trusted_proxy_cidrs(cls, value: object) -> object:
        """Parse and canonicalize the explicitly trusted proxy CIDR allowlist."""
        if isinstance(value, str):
            values = [part.strip() for part in value.split(",") if part.strip()]
        elif isinstance(value, list):
            values = value
        else:
            return value
        try:
            return [str(ip_network(str(part), strict=False)) for part in values]
        except ValueError as exc:
            raise ValueError("TRUSTED_PROXY_CIDRS must contain valid IPv4 or IPv6 CIDRs") from exc

    @field_validator("cors_allowed_origins")
    @classmethod
    def _reject_wildcard_origin(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("wildcard CORS origins are not allowed with cookie authentication")
        return value

    @field_validator("database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATABASE_URL must use the synchronous psycopg 3 driver (postgresql+psycopg://)"
            )
        return value

    @field_validator("redis_url")
    @classmethod
    def _require_redis_scheme(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must start with redis:// or rediss://")
        return value

    @field_validator("api_mem_limit", "ingest_worker_mem_limit", "train_worker_mem_limit")
    @classmethod
    def _validate_memory_size(cls, value: str) -> str:
        if parse_memory_mb(value) <= 0:
            raise ValueError("memory limits must be greater than zero")
        return value

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        problems = [
            *self._memory_problems(),
            *self._limit_problems(),
            *self._secret_problems(),
        ]
        if problems:
            raise ValueError("inconsistent settings: " + "; ".join(problems))
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def inference_max_warm_request_seconds(self) -> float:
        """Longest a prediction request can take when the model is already cached."""
        return self.inference_queue_wait_ms / 1000 + self.inference_timeout_s

    @property
    def inference_max_cold_request_seconds(self) -> float:
        """Longest a prediction request can take when the artifact must be loaded first."""
        return self.inference_max_warm_request_seconds + self.inference_load_timeout_s

    def _memory_problems(self) -> list[str]:
        """A budget may use at most 80% of its container limit, which leaves 20% headroom."""
        limits = {
            "TRAIN_WORKER_MEM_LIMIT": self.train_worker_mem_limit,
            "INGEST_WORKER_MEM_LIMIT": self.ingest_worker_mem_limit,
            "API_MEM_LIMIT": self.api_mem_limit,
        }
        checks = (
            ("TRAIN_MEMORY_BUDGET_MB", self.train_memory_budget_mb, "TRAIN_WORKER_MEM_LIMIT"),
            ("INGEST_MEMORY_BUDGET_MB", self.ingest_memory_budget_mb, "INGEST_WORKER_MEM_LIMIT"),
            ("INFERENCE_CACHE_MAX_MB", self.inference_cache_max_mb, "API_MEM_LIMIT"),
        )
        problems: list[str] = []
        for name, budget_mib, limit_name in checks:
            limit_mib = parse_memory_mb(limits[limit_name])
            if budget_mib * 100 > limit_mib * MAX_MEMORY_BUDGET_PERCENT:
                problems.append(
                    f"{name}={budget_mib} exceeds {MAX_MEMORY_BUDGET_PERCENT}% of "
                    f"{limit_name}={limits[limit_name]}"
                )
        return problems

    def _limit_problems(self) -> list[str]:
        problems: list[str] = []
        if self.inference_max_concurrency_per_deployment > self.inference_max_concurrency:
            problems.append(
                "INFERENCE_MAX_CONCURRENCY_PER_DEPLOYMENT must not exceed INFERENCE_MAX_CONCURRENCY"
            )
        if self.max_generated_features < self.max_categories_per_feature:
            problems.append("MAX_GENERATED_FEATURES must be at least MAX_CATEGORIES_PER_FEATURE")
        if self.max_queued_jobs_per_user > self.max_queued_training_jobs:
            problems.append("MAX_QUEUED_JOBS_PER_USER must not exceed MAX_QUEUED_TRAINING_JOBS")
        if self.session_idle_timeout_minutes > self.session_absolute_timeout_hours * 60:
            problems.append(
                "SESSION_IDLE_TIMEOUT_MINUTES must not exceed SESSION_ABSOLUTE_TIMEOUT_HOURS"
            )
        if self.session_remembered_idle_timeout_minutes > self.session_absolute_timeout_hours * 60:
            problems.append(
                "SESSION_REMEMBERED_IDLE_TIMEOUT_MINUTES must not exceed "
                "SESSION_ABSOLUTE_TIMEOUT_HOURS"
            )
        if (
            self.anonymous_session_idle_timeout_minutes
            > self.anonymous_session_absolute_timeout_minutes
        ):
            problems.append(
                "ANONYMOUS_SESSION_IDLE_TIMEOUT_MINUTES must not exceed "
                "ANONYMOUS_SESSION_ABSOLUTE_TIMEOUT_MINUTES"
            )
        if self.login_progressive_backoff_base_seconds > self.login_progressive_backoff_max_seconds:
            problems.append(
                "LOGIN_PROGRESSIVE_BACKOFF_BASE_SECONDS must not exceed "
                "LOGIN_PROGRESSIVE_BACKOFF_MAX_SECONDS"
            )
        if self.ingest_stale_after_seconds <= self.ingest_heartbeat_interval_seconds * 2:
            problems.append(
                "INGEST_STALE_AFTER_SECONDS must exceed twice INGEST_HEARTBEAT_INTERVAL_SECONDS"
            )
        if self.ingest_dispatch_grace_seconds < self.ingest_dispatch_interval_seconds:
            problems.append(
                "INGEST_DISPATCH_GRACE_SECONDS must be at least INGEST_DISPATCH_INTERVAL_SECONDS"
            )
        if self.training_stale_after_seconds <= self.training_heartbeat_interval_seconds * 2:
            problems.append(
                "TRAINING_STALE_AFTER_SECONDS must exceed twice TRAINING_HEARTBEAT_INTERVAL_SECONDS"
            )
        if self.training_dispatch_grace_seconds < self.training_dispatch_interval_seconds:
            problems.append(
                "TRAINING_DISPATCH_GRACE_SECONDS must be at least "
                "TRAINING_DISPATCH_INTERVAL_SECONDS"
            )
        return problems

    def _secret_problems(self) -> list[str]:
        """Secret rules. Length and placeholder checks cannot prove cryptographic randomness."""
        problems: list[str] = []
        secret = self.secret_key.get_secret_value()
        pepper = self.api_key_pepper.get_secret_value()
        auth_pepper = self.auth_rate_limit_pepper.get_secret_value()
        if len({secret, pepper, auth_pepper}) != 3:
            problems.append(
                "SECRET_KEY, API_KEY_PEPPER and AUTH_RATE_LIMIT_PEPPER must be different values"
            )
        if self.is_production:
            for name, value, placeholder in (
                ("SECRET_KEY", secret, DEFAULT_SECRET_KEY),
                ("API_KEY_PEPPER", pepper, DEFAULT_API_KEY_PEPPER),
                ("AUTH_RATE_LIMIT_PEPPER", auth_pepper, DEFAULT_AUTH_RATE_LIMIT_PEPPER),
            ):
                if value == placeholder or len(value) < MIN_PRODUCTION_SECRET_LENGTH:
                    problems.append(
                        f"{name} must not be the placeholder and must be at least "
                        f"{MIN_PRODUCTION_SECRET_LENGTH} characters in production"
                    )
            if not self.session_cookie_secure:
                problems.append("SESSION_COOKIE_SECURE must be true in production")
        return problems


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, validated once on first use."""
    return Settings()

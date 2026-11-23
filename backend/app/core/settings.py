"""Application settings and resource limits (ADR-0009).

Every limit is an environment variable, so it can be tuned without code changes.
Cross-field rules are checked when the settings are first loaded: an inconsistent
configuration refuses to boot instead of failing later under load.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-me-in-production"
MIN_PRODUCTION_SECRET_LENGTH = 32

_MEMORY_PATTERN = re.compile(
    r"^(?P<number>\d+(?:\.\d+)?)(?P<unit>[kmg]?)(?:i?b)?$",
    re.IGNORECASE,
)
_MIB_PER_UNIT = {"": 1 / (1024 * 1024), "k": 1 / 1024, "m": 1.0, "g": 1024.0}


def parse_memory_mb(value: str) -> float:
    """Convert a Docker-style memory size such as "4g" or "1536m" to MiB.

    A bare number is bytes, as in Docker. Raises ValueError for anything else.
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
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    secret_key: SecretStr = SecretStr(DEFAULT_SECRET_KEY)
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
    session_absolute_timeout_hours: int = Field(default=168, gt=0)
    session_cookie_secure: bool = False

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
    inference_load_timeout_s: int = Field(default=10, gt=0)
    inference_timeout_s: int = Field(default=5, gt=0)
    inference_cache_max_models: int = Field(default=8, gt=0)
    inference_cache_max_mb: int = Field(default=256, gt=0)
    inference_cache_size_factor: float = Field(default=3.0, ge=1.0)

    # --- API keys and prediction logs ---
    api_key_rotation_grace_hours: int = Field(default=24, ge=0)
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
            *self._production_problems(),
        ]
        if problems:
            raise ValueError("inconsistent settings: " + "; ".join(problems))
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def _memory_problems(self) -> list[str]:
        """Budgets must fit inside the container limits that Compose will enforce."""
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
        return [
            f"{name}={budget} exceeds {limit_name}={limits[limit_name]}"
            for name, budget, limit_name in checks
            if budget > parse_memory_mb(limits[limit_name])
        ]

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
        return problems

    def _production_problems(self) -> list[str]:
        if not self.is_production:
            return []
        problems: list[str] = []
        secret = self.secret_key.get_secret_value()
        if secret == DEFAULT_SECRET_KEY or len(secret) < MIN_PRODUCTION_SECRET_LENGTH:
            problems.append(
                f"SECRET_KEY must be random and at least {MIN_PRODUCTION_SECRET_LENGTH} "
                "characters in production"
            )
        if not self.session_cookie_secure:
            problems.append("SESSION_COOKIE_SECURE must be true in production")
        return problems


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, validated once on first use."""
    return Settings()

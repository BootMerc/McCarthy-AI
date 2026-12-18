"""Atomic Redis authentication throttles and trusted-proxy client IP resolution."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
from dataclasses import dataclass

from pydantic import SecretStr
from redis import Redis
from redis.exceptions import RedisError

from mccarthy_api.core.settings import Settings

_ROLLING_WINDOW = """
local key = KEYS[1]
local redis_time = redis.call('TIME')
local now = tonumber(redis_time[1]) * 1000 + math.floor(tonumber(redis_time[2]) / 1000)
local window = tonumber(ARGV[1])
local member = ARGV[2]
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
  local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry = math.max(1, math.ceil((tonumber(first[2]) + window - now) / 1000))
  redis.call('PEXPIRE', key, window)
  return {0, count, retry}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window)
return {1, count + 1, 0}
"""

_INSPECT_WINDOW = """
local key = KEYS[1]
local redis_time = redis.call('TIME')
local now = tonumber(redis_time[1]) * 1000 + math.floor(tonumber(redis_time[2]) / 1000)
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count < limit then return {1, count, 0} end
local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local retry = math.max(1, math.ceil((tonumber(first[2]) + window - now) / 1000))
return {0, count, retry}
"""


class RateLimiterUnavailable(RuntimeError):
    """Redis could not be consulted; callers must fail closed with HTTP 503."""


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    count: int
    retry_after: int


def pseudonymize_email(email: str, pepper: SecretStr) -> str:
    """Create a stable HMAC pseudonym; plaintext email never becomes a Redis key."""
    return hmac.new(
        pepper.get_secret_value().encode(), email.strip().lower().encode(), hashlib.sha256
    ).hexdigest()


class AuthRateLimiter:
    """Redis-backed independent rolling-window counters for login and registration."""

    def __init__(self, redis: Redis, settings: Settings) -> None:
        self.redis = redis
        self.settings = settings

    def _consume(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        try:
            allowed, count, retry = self.redis.eval(
                _ROLLING_WINDOW,
                1,
                key,
                window_seconds * 1000,
                secrets.token_hex(16),
                limit,
            )
        except RedisError as exc:
            raise RateLimiterUnavailable("Authentication throttling is unavailable.") from exc
        return RateLimitResult(bool(allowed), int(count), int(retry))

    def _inspect(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        try:
            allowed, count, retry = self.redis.eval(
                _INSPECT_WINDOW, 1, key, window_seconds * 1000, limit
            )
        except RedisError as exc:
            raise RateLimiterUnavailable("Authentication throttling is unavailable.") from exc
        return RateLimitResult(bool(allowed), int(count), int(retry))

    def check_login(self, email: str, client_ip: str) -> tuple[RateLimitResult, RateLimitResult]:
        email_key = pseudonymize_email(email, self.settings.auth_rate_limit_pepper)
        email_result = self._inspect(
            f"auth:login:email:{email_key}",
            self.settings.login_email_failure_limit,
            self.settings.login_email_window_minutes * 60,
        )
        ip_result = self._inspect(
            f"auth:login:ip:{client_ip}",
            self.settings.login_ip_failure_limit,
            self.settings.login_ip_window_minutes * 60,
        )
        try:
            remaining = int(self.redis.ttl(f"auth:login:ip-cooldown:{client_ip}"))
        except RedisError as exc:
            raise RateLimiterUnavailable("Authentication throttling is unavailable.") from exc
        if remaining > 0:
            ip_result = RateLimitResult(False, ip_result.count, remaining)
        return email_result, ip_result

    def record_login_failure(
        self, email: str, client_ip: str
    ) -> tuple[RateLimitResult, RateLimitResult]:
        email_key = pseudonymize_email(email, self.settings.auth_rate_limit_pepper)
        email_result = self._consume(
            f"auth:login:email:{email_key}",
            self.settings.login_email_failure_limit,
            self.settings.login_email_window_minutes * 60,
        )
        ip_result = self._consume(
            f"auth:login:ip:{client_ip}",
            self.settings.login_ip_failure_limit,
            self.settings.login_ip_window_minutes * 60,
        )
        if ip_result.count >= self.settings.login_ip_failure_limit:
            try:
                self.redis.set(
                    f"auth:login:ip-cooldown:{client_ip}",
                    "1",
                    ex=self.settings.login_ip_cooldown_minutes * 60,
                )
            except RedisError as exc:
                raise RateLimiterUnavailable("Authentication throttling is unavailable.") from exc
        return email_result, ip_result

    def clear_login_email_failures(self, email: str) -> None:
        key = pseudonymize_email(email, self.settings.auth_rate_limit_pepper)
        try:
            self.redis.delete(f"auth:login:email:{key}")
        except RedisError as exc:
            raise RateLimiterUnavailable("Authentication throttling is unavailable.") from exc

    def record_registration_attempt(
        self, email: str, client_ip: str
    ) -> tuple[RateLimitResult, RateLimitResult]:
        email_key = pseudonymize_email(email, self.settings.auth_rate_limit_pepper)
        return (
            self._consume(
                f"auth:register:ip:{client_ip}",
                self.settings.registration_ip_attempt_limit,
                self.settings.registration_ip_window_minutes * 60,
            ),
            self._consume(
                f"auth:register:email:{email_key}",
                self.settings.registration_email_attempt_limit,
                self.settings.registration_email_window_minutes * 60,
            ),
        )


def resolve_client_ip(peer: str | None, forwarded_for: str | None, settings: Settings) -> str:
    """Trust X-Forwarded-For only when the direct peer is in the configured proxy CIDRs."""
    if peer is None:
        raise ValueError("A direct peer IP address is required.")
    direct = ipaddress.ip_address(peer)
    trusted = [ipaddress.ip_network(cidr) for cidr in settings.trusted_proxy_cidrs]
    if not any(direct in network for network in trusted) or not forwarded_for:
        return str(direct)
    chain = [ipaddress.ip_address(part.strip()) for part in forwarded_for.split(",")]
    chain.append(direct)
    for address in reversed(chain):
        if not any(address in network for network in trusted):
            return str(address)
    return str(direct)


def progressive_backoff_seconds(failure_count: int, settings: Settings) -> int:
    """Exponential delay capped by the configured maximum."""
    if failure_count <= 0:
        return 0
    return int(
        min(
            settings.login_progressive_backoff_max_seconds,
            settings.login_progressive_backoff_base_seconds * (2 ** (failure_count - 1)),
        )
    )

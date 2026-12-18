"""Real Redis concurrency and isolation checks for authentication throttling."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv6Address
from uuid import uuid4

import pytest
from redis import Redis

from mccarthy_api.accounts.rate_limits import AuthRateLimiter, pseudonymize_email
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration


def test_registration_rolling_windows_are_atomic_and_isolated() -> None:
    """Concurrent duplicate-email attempts cannot exceed either configured limit."""
    settings = get_settings()
    client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    email = f"auth-limit-{uuid4().hex}@example.test"
    client_ip = str(IPv6Address(uuid4().int))
    email_key = pseudonymize_email(email, settings.auth_rate_limit_pepper)
    keys = [f"auth:register:ip:{client_ip}", f"auth:register:email:{email_key}"]
    limiter = AuthRateLimiter(client, settings)
    try:
        client.delete(*keys)
        with ThreadPoolExecutor(max_workers=16) as executor:
            results = list(
                executor.map(
                    lambda _: limiter.record_registration_attempt(email, client_ip),
                    range(32),
                )
            )

        allowed_ip = sum(result[0].allowed for result in results)
        allowed_email = sum(result[1].allowed for result in results)
        assert allowed_ip == settings.registration_ip_attempt_limit
        assert allowed_email == settings.registration_email_attempt_limit
        assert client.zcard(keys[0]) == settings.registration_ip_attempt_limit
        assert client.zcard(keys[1]) == settings.registration_email_attempt_limit
    finally:
        client.delete(*keys)
        client.close()


def test_login_email_and_ip_counters_are_independent_and_success_clears_only_email() -> None:
    settings = get_settings()
    client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    email = f"auth-login-{uuid4().hex}@example.test"
    client_ip = str(IPv6Address(uuid4().int))
    email_key = pseudonymize_email(email, settings.auth_rate_limit_pepper)
    keys = [f"auth:login:email:{email_key}", f"auth:login:ip:{client_ip}"]
    limiter = AuthRateLimiter(client, settings)
    try:
        client.delete(*keys)
        for _ in range(2):
            limiter.record_login_failure(email, client_ip)
        assert client.zcard(keys[0]) == 2
        assert client.zcard(keys[1]) == 2
        limiter.clear_login_email_failures(email)
        assert client.exists(keys[0]) == 0
        assert client.zcard(keys[1]) == 2
    finally:
        client.delete(*keys, f"auth:login:ip-cooldown:{client_ip}")
        client.close()

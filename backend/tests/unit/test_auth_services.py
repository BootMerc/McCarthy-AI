"""Unit tests for the Phase 2 password, session, CSRF and throttling services."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from argon2 import extract_parameters
from pydantic import SecretStr
from starlette.responses import Response

from mccarthy_api.accounts.csrf import create_csrf_token, verify_csrf_token
from mccarthy_api.accounts.passwords import (
    PasswordPolicyError,
    dummy_password_hash,
    hash_password,
    needs_rehash,
    normalize_password,
    rehash_password,
    validate_new_password,
    verify_password,
)
from mccarthy_api.accounts.rate_limits import (
    AuthRateLimiter,
    RateLimiterUnavailable,
    RateLimitResult,
    progressive_backoff_seconds,
    pseudonymize_email,
    resolve_client_ip,
)
from mccarthy_api.accounts.sessions import (
    clear_session_cookie,
    create_session,
    get_session,
    revoke_all,
    revoke_current,
    rotate_to_authenticated,
    session_cookie_name,
    set_session_cookie,
)
from mccarthy_api.core.settings import Settings

DATABASE_URL = "postgresql+psycopg://user:password@localhost:5432/mccarthy"
REDIS_URL = "redis://localhost:6379/0"
SECRET = SecretStr("a-distinct-csrf-secret-key-for-unit-tests-123456")
PEPPER = SecretStr("a-distinct-rate-limit-pepper-for-unit-tests-123456")


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "development",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
        "secret_key": SECRET,
        "auth_rate_limit_pepper": PEPPER,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_argon2id_uses_approved_baseline_and_unique_salts() -> None:
    first = hash_password("a secure passphrase with spaces")
    second = hash_password("a secure passphrase with spaces")
    parameters = extract_parameters(first)
    assert parameters.memory_cost == 19 * 1024
    assert parameters.time_cost == 2
    assert parameters.parallelism == 1
    assert first != second
    assert verify_password("a secure passphrase with spaces", first)
    assert not verify_password("A secure passphrase with spaces", first)


def test_password_nfc_normalization_is_consistent() -> None:
    composed = "café with a secure phrase"
    decomposed = "cafe\u0301 with a secure phrase"
    assert normalize_password(composed) == normalize_password(decomposed)
    encoded = hash_password(composed)
    assert verify_password(decomposed, encoded)


def test_password_policy_preserves_spaces_and_case() -> None:
    password = "  Secure Passphrase 2026  "
    assert normalize_password(password) == password
    encoded = hash_password(password)
    assert verify_password(password, encoded)
    assert not verify_password(password.strip(), encoded)


@pytest.mark.parametrize("length", [14, 129])
def test_password_length_outside_policy_is_rejected(length: int) -> None:
    with pytest.raises(PasswordPolicyError):
        normalize_password("x" * length)


@pytest.mark.parametrize("length", [15, 128])
def test_password_length_boundaries_are_accepted(length: int) -> None:
    assert len(normalize_password("x" * length)) == length


def test_password_blocklist_rejects_known_common_examples() -> None:
    with pytest.raises(PasswordPolicyError, match="less common"):
        validate_new_password("passwordpassword")


def test_password_hash_never_truncates_and_invalid_hashes_fail_closed() -> None:
    with pytest.raises(PasswordPolicyError):
        hash_password("x" * 129)
    assert not verify_password("valid length passphrase", "not-an-argon2-hash")


def test_rehash_detection_and_rehash_upgrade() -> None:
    current = hash_password("a current secure passphrase")
    assert not needs_rehash(current)
    upgraded = rehash_password("a current secure passphrase")
    assert verify_password("a current secure passphrase", upgraded)
    assert not needs_rehash(upgraded)


def test_dummy_hash_is_a_valid_argon2_hash() -> None:
    assert verify_password("mccarthy-dummy-password-never-used-2026", dummy_password_hash())


def test_csrf_token_is_session_bound_and_secret_rotation_invalidates_it() -> None:
    token = create_csrf_token("opaque-session-token", SECRET)
    assert verify_csrf_token("opaque-session-token", token, SECRET)
    assert not verify_csrf_token("another-session-token", token, SECRET)
    assert not verify_csrf_token("opaque-session-token", token, SecretStr("rotated-secret"))
    assert not verify_csrf_token("opaque-session-token", None, SECRET)
    assert not verify_csrf_token("opaque-session-token", "bad", SECRET)


def test_csrf_token_rejects_non_ascii_session_tokens() -> None:
    assert not verify_csrf_token("non-ascii-☃", "a" * 64, SECRET)


class FakeDatabase:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.flushed = 0
        self.scalar_result: object | None = None
        self.executed: object | None = None

    def add(self, value: object) -> None:
        self.added.append(value)

    def flush(self) -> None:
        self.flushed += 1

    def scalar(self, statement: object) -> object | None:
        self.statement = statement
        return self.scalar_result

    def execute(self, statement: object) -> SimpleNamespace:
        self.executed = statement
        return SimpleNamespace(rowcount=3)


def test_session_token_is_256_bit_random_and_only_digest_is_persisted() -> None:
    db = FakeDatabase()
    settings = make_settings()
    user_id = uuid4()
    credential = create_session(db, settings, user_id=user_id, now=datetime(2026, 1, 1, tzinfo=UTC))
    record = credential.record
    assert len(__import__("base64").urlsafe_b64decode(credential.token + "=")) == 32
    assert record.token_hash == hashlib.sha256(credential.token.encode("ascii")).digest()
    assert credential.token.encode("ascii") not in record.token_hash
    assert record.user_id == user_id
    assert record.absolute_expires_at - record.created_at == timedelta(days=15)
    assert record.idle_expires_at - record.created_at == timedelta(hours=8)


def test_anonymous_and_remembered_session_expiries() -> None:
    db = FakeDatabase()
    settings = make_settings()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    anonymous = create_session(db, settings, now=now).record
    assert anonymous.idle_expires_at - now == timedelta(minutes=30)
    assert anonymous.absolute_expires_at - now == timedelta(hours=2)
    with pytest.raises(ValueError, match="Anonymous"):
        create_session(db, settings, remember_me=True, now=now)
    remembered = create_session(db, settings, user_id=uuid4(), remember_me=True, now=now).record
    assert remembered.idle_expires_at - now == timedelta(days=15)
    assert remembered.absolute_expires_at - now == timedelta(days=15)


def test_session_lookup_requires_a_matching_live_authenticated_record() -> None:
    db = FakeDatabase()
    settings = make_settings()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    credential = create_session(db, settings, user_id=uuid4(), now=now)
    db.scalar_result = credential.record
    assert get_session(db, settings, credential.token, require_user=True, now=now)
    db.scalar_result = None  # FakeDatabase stands in for the digest-indexed lookup.
    assert get_session(db, settings, "wrong-session-cookie", require_user=True, now=now) is None
    db.scalar_result = credential.record
    assert get_session(db, settings, "☃", now=now) is None
    credential.record.revoked_at = now
    assert get_session(db, settings, credential.token, now=now) is None


def test_session_expiry_checks_absolute_and_idle_limits() -> None:
    db = FakeDatabase()
    settings = make_settings()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    credential = create_session(db, settings, user_id=uuid4(), now=now)
    db.scalar_result = credential.record
    assert get_session(db, settings, credential.token, now=now + timedelta(hours=8, minutes=4))
    expired_db = FakeDatabase()
    expired = create_session(expired_db, settings, user_id=uuid4(), now=now)
    expired_db.scalar_result = expired.record
    assert (
        get_session(expired_db, settings, expired.token, now=now + timedelta(hours=8, minutes=6))
        is None
    )
    assert get_session(db, settings, credential.token, now=now + timedelta(days=15)) is None


def test_session_activity_writes_are_coalesced_without_sliding_absolute_expiry() -> None:
    db = FakeDatabase()
    settings = make_settings()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    credential = create_session(db, settings, user_id=uuid4(), now=now)
    record = credential.record
    absolute_expiry = record.absolute_expires_at
    db.scalar_result = record

    get_session(db, settings, credential.token, now=now + timedelta(minutes=2))
    assert record.last_seen_at == now
    get_session(db, settings, credential.token, now=now + timedelta(minutes=6))
    assert record.last_seen_at == now + timedelta(minutes=6)
    assert record.idle_expires_at == now + timedelta(minutes=6, hours=8)
    assert record.absolute_expires_at == absolute_expiry
    assert db.flushed >= 2


def test_session_rotation_revokes_anonymous_and_creates_new_identity() -> None:
    db = FakeDatabase()
    settings = make_settings()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    anonymous = create_session(db, settings, now=now).record
    user_id = uuid4()
    authenticated = rotate_to_authenticated(
        db, settings, anonymous, user_id, remember_me=True, now=now
    )
    assert anonymous.revoked_at == now
    assert authenticated.record.user_id == user_id
    assert authenticated.record.token_hash != anonymous.token_hash


def test_revoke_current_and_revoke_all() -> None:
    db = FakeDatabase()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    record = create_session(db, make_settings(), user_id=uuid4(), now=now).record
    revoke_current(db, record, now=now)
    assert record.revoked_at == now
    db.scalar_result = 3
    assert revoke_all(db, record.user_id, now=now + timedelta(seconds=1)) == 3


def test_cookie_attributes_and_environment_specific_name() -> None:
    development = make_settings()
    credential = create_session(FakeDatabase(), development, user_id=uuid4(), remember_me=False)
    response = Response()
    set_session_cookie(response, development, credential)
    cookie = response.headers["set-cookie"].lower()
    assert "mccarthy_session=" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    assert "secure" not in cookie and "domain=" not in cookie
    clear = Response()
    clear_session_cookie(clear, development)
    assert 'mccarthy_session="";' in clear.headers["set-cookie"]
    production = make_settings(
        app_env="production",
        secret_key="s" * 40,
        api_key_pepper="p" * 40,
        auth_rate_limit_pepper="r" * 40,
        session_cookie_secure=True,
    )
    assert session_cookie_name(production) == "__Host-mccarthy_session"
    remembered = create_session(FakeDatabase(), production, user_id=uuid4(), remember_me=True)
    production_response = Response()
    set_session_cookie(production_response, production, remembered)
    production_cookie = production_response.headers["set-cookie"].lower()
    assert "__host-mccarthy_session=" in production_cookie
    assert "secure" in production_cookie and "httponly" in production_cookie
    assert "samesite=lax" in production_cookie and "path=/" in production_cookie
    assert "max-age=" in production_cookie and "expires=" in production_cookie


def test_email_pseudonyms_are_stable_and_not_plaintext() -> None:
    first = pseudonymize_email(" Person@Example.com ", PEPPER)
    assert first == pseudonymize_email("person@example.com", PEPPER)
    assert "person@example.com" not in first
    assert first != pseudonymize_email("person@example.com", SecretStr("different-pepper"))


def test_trusted_proxy_resolution_ignores_untrusted_forwarded_headers() -> None:
    settings = make_settings(trusted_proxy_cidrs=["10.0.0.0/8"])
    assert resolve_client_ip("203.0.113.8", "198.51.100.2", settings) == "203.0.113.8"
    assert resolve_client_ip("10.0.0.2", "198.51.100.2, 10.0.0.1", settings) == "198.51.100.2"


def test_progressive_backoff_is_exponential_and_capped() -> None:
    settings = make_settings()
    assert [progressive_backoff_seconds(n, settings) for n in range(5)] == [0, 1, 2, 4, 8]
    assert progressive_backoff_seconds(20, settings) == 30


class FakeRedis:
    def __init__(self) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.fail = False
        self.ttl_value = -2

    def eval(self, *args: object) -> list[int]:
        self.calls.append(args)
        if self.fail:
            from redis.exceptions import ConnectionError

            raise ConnectionError("offline")
        return [1, 1, 0]

    def delete(self, key: str) -> int:
        self.calls.append(("delete", key))
        return 1

    def ttl(self, key: str) -> int:
        self.calls.append(("ttl", key))
        return self.ttl_value

    def set(self, key: str, value: str, *, ex: int) -> bool:
        self.calls.append(("set", key, value, ex))
        return True


def test_rate_limiter_uses_independent_pseudonymized_keys_and_atomic_scripts() -> None:
    redis = FakeRedis()
    limiter = AuthRateLimiter(redis, make_settings())  # type: ignore[arg-type]
    email_result, ip_result = limiter.check_login("person@example.com", "203.0.113.5")
    assert email_result == ip_result == RateLimitResult(True, 1, 0)
    assert len(redis.calls) == 3
    keys = [str(call[2]) for call in redis.calls[:2]]
    assert "person@example.com" not in " ".join(keys)
    assert keys[0] != keys[1]
    limiter.record_login_failure("person@example.com", "203.0.113.5")
    limiter.record_registration_attempt("person@example.com", "203.0.113.5")
    assert len(redis.calls) == 7


def test_rate_limiter_fails_closed_when_redis_is_unavailable() -> None:
    redis = FakeRedis()
    redis.fail = True
    limiter = AuthRateLimiter(redis, make_settings())  # type: ignore[arg-type]
    with pytest.raises(RateLimiterUnavailable):
        limiter.check_login("person@example.com", "203.0.113.5")


def test_login_ip_cooldown_uses_its_configured_duration() -> None:
    redis = FakeRedis()
    settings = make_settings(login_ip_failure_limit=1, login_ip_cooldown_minutes=7)
    limiter = AuthRateLimiter(redis, settings)  # type: ignore[arg-type]
    limiter.record_login_failure("person@example.com", "203.0.113.5")
    cooldown = [call for call in redis.calls if call[0] == "set"]
    assert cooldown == [("set", "auth:login:ip-cooldown:203.0.113.5", "1", 420)]
    redis.ttl_value = 317
    _, ip_result = limiter.check_login("person@example.com", "203.0.113.5")
    assert not ip_result.allowed
    assert ip_result.retry_after == 317

"""Cryptographic and response contracts for deployment-scoped API keys."""

from __future__ import annotations

import hashlib
import hmac
import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from mccarthy_api.core.settings import Settings
from mccarthy_api.deployments.api_key_service import (
    API_KEY_PATTERN,
    api_key_status,
    authenticate_deployment_api_key,
    digest_api_key,
    generate_api_key,
)
from mccarthy_api.deployments.api_keys_router import (
    DeploymentAPIKeyCreateRequest,
    _key_response,
)
from mccarthy_api.deployments.models import DeploymentAPIKey

DATABASE_URL = "postgresql+psycopg://app_user:db-password-123@localhost:5432/app_db"
REDIS_URL = "redis://localhost:6379/0"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "development",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
        "secret_key": "s" * 40,
        "api_key_pepper": "p" * 40,
        "auth_rate_limit_pepper": "a" * 40,
    }
    values.update(overrides)
    return Settings(**values)


class ScalarSession:
    """Minimal session stand-in for exercising the prefix-based authentication lookup."""

    def __init__(self, record: DeploymentAPIKey | None) -> None:
        self.record = record
        self.calls = 0

    def scalar(self, _statement: object) -> DeploymentAPIKey | None:
        self.calls += 1
        return self.record


def make_key_record(
    *,
    token: str,
    settings: Settings,
    revoked_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> DeploymentAPIKey:
    match = API_KEY_PATTERN.fullmatch(token)
    assert match is not None
    return cast(
        DeploymentAPIKey,
        SimpleNamespace(
            id=uuid4(),
            deployment_id=uuid4(),
            owner_id=uuid4(),
            prefix=match.group("prefix"),
            key_digest=digest_api_key(token, settings),
            label="Production key",
            created_at=datetime(2026, 12, 1, tzinfo=UTC),
            expires_at=expires_at,
            revoked_at=revoked_at,
            rotated_from_id=None,
        ),
    )


def test_generated_key_has_256_bit_secret_and_separate_public_prefix() -> None:
    settings = make_settings()

    token, prefix, digest = generate_api_key(settings)

    assert re.fullmatch(r"mk_[0-9a-f]{16}_[0-9a-f]{64}", token)
    assert API_KEY_PATTERN.fullmatch(token) is not None
    assert len(bytes.fromhex(token.rsplit("_", maxsplit=1)[1])) == 32
    assert token.split("_")[1] == prefix
    assert len(digest) == hashlib.sha256().digest_size
    assert generate_api_key(settings)[0] != token


def test_digest_is_hmac_sha256_of_the_complete_token_using_only_api_key_pepper() -> None:
    settings = make_settings()
    token, _, digest = generate_api_key(settings)

    expected = hmac.new(b"p" * 40, token.encode("ascii"), hashlib.sha256).digest()
    wrong_secret_key = hmac.new(b"s" * 40, token.encode("ascii"), hashlib.sha256).digest()

    assert digest == expected
    assert digest_api_key(token, settings) == expected
    assert digest != wrong_secret_key


def test_authentication_uses_prefix_lookup_and_constant_time_digest_contract() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    record = make_key_record(token=token, settings=settings)
    db = cast(Session, ScalarSession(record))

    assert authenticate_deployment_api_key(db, token, settings) is record
    assert cast(ScalarSession, db).calls == 1


@pytest.mark.parametrize(
    "token", ["", "mk_bad_bad", "mk_123_" + "a" * 64, "mk_" + "A" * 12 + "_" + "b" * 64]
)
def test_authentication_rejects_malformed_tokens_before_database_lookup(token: str) -> None:
    db = cast(Session, ScalarSession(None))

    assert authenticate_deployment_api_key(db, token, make_settings()) is None
    assert cast(ScalarSession, db).calls == 0


def test_authentication_rejects_unknown_prefix_and_mismatched_digest() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    unknown = cast(Session, ScalarSession(None))
    wrong_digest = make_key_record(token=token, settings=settings)
    wrong_digest.key_digest = b"x" * 32

    assert authenticate_deployment_api_key(unknown, token, settings) is None
    assert (
        authenticate_deployment_api_key(cast(Session, ScalarSession(wrong_digest)), token, settings)
        is None
    )


def test_pepper_rotation_invalidates_keys_but_secret_key_rotation_does_not() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    record = make_key_record(token=token, settings=settings)
    db = cast(Session, ScalarSession(record))

    changed_secret_key = make_settings(secret_key="z" * 40)
    changed_pepper = make_settings(api_key_pepper="q" * 40)

    assert authenticate_deployment_api_key(db, token, changed_secret_key) is record
    assert authenticate_deployment_api_key(db, token, changed_pepper) is None


def test_authentication_rejects_revoked_and_expired_keys_but_accepts_grace_keys() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    now = datetime(2026, 12, 30, tzinfo=UTC)
    revoked = make_key_record(token=token, settings=settings, revoked_at=now - timedelta(seconds=1))
    expired = make_key_record(token=token, settings=settings, expires_at=now)
    in_grace = make_key_record(token=token, settings=settings, expires_at=now + timedelta(hours=1))

    assert (
        authenticate_deployment_api_key(
            cast(Session, ScalarSession(revoked)), token, settings, now=now
        )
        is None
    )
    assert (
        authenticate_deployment_api_key(
            cast(Session, ScalarSession(expired)), token, settings, now=now
        )
        is None
    )
    assert (
        authenticate_deployment_api_key(
            cast(Session, ScalarSession(in_grace)), token, settings, now=now
        )
        is in_grace
    )
    assert (
        authenticate_deployment_api_key(
            cast(Session, ScalarSession(in_grace)), token, settings, now=now + timedelta(hours=1)
        )
        is None
    )


def test_api_key_status_distinguishes_active_grace_expired_and_revoked() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    now = datetime(2026, 12, 30, tzinfo=UTC)
    active = make_key_record(token=token, settings=settings)
    grace = make_key_record(token=token, settings=settings, expires_at=now + timedelta(hours=1))
    expired = make_key_record(token=token, settings=settings, expires_at=now - timedelta(seconds=1))
    revoked = make_key_record(token=token, settings=settings, revoked_at=now)

    assert api_key_status(active, now=now) == "active"
    assert api_key_status(grace, now=now) == "grace"
    assert api_key_status(expired, now=now) == "expired"
    assert api_key_status(revoked, now=now) == "revoked"


def test_create_request_normalizes_and_rejects_invalid_labels() -> None:
    assert (
        DeploymentAPIKeyCreateRequest(label="  Production ingress  ").label == "Production ingress"
    )
    assert DeploymentAPIKeyCreateRequest().label == "Default key"
    for label in ("", " ", "   "):
        with pytest.raises(ValidationError):
            DeploymentAPIKeyCreateRequest(label=label)
    with pytest.raises(ValidationError):
        DeploymentAPIKeyCreateRequest(label="x" * 81)
    with pytest.raises(ValidationError):
        DeploymentAPIKeyCreateRequest.model_validate(
            {"label": "Production", "owner_id": str(uuid4())}
        )


def test_safe_key_response_does_not_expose_plaintext_or_digest() -> None:
    settings = make_settings()
    token, _, _ = generate_api_key(settings)
    record = make_key_record(token=token, settings=settings)

    response = _key_response(record).model_dump(mode="json")

    assert response["label"] == "Production key"
    assert response["status"] == "active"
    assert "key" not in response
    assert "key_digest" not in response

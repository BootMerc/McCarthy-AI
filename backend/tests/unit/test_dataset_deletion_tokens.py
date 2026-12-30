"""Signed deletion-impact tokens are short-lived and bound to their exact owner/resource."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.deletion_tokens import (
    IMPACT_TOKEN_TTL,
    impact_fingerprint,
    issue_impact_token,
    issue_resource_impact_token,
    verify_impact_token,
    verify_resource_impact_token,
)


def make_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="development",
        secret_key="a-test-only-secret-for-impact-tokens",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
    )


def test_impact_token_is_valid_only_for_the_same_owner_dataset_and_snapshot() -> None:
    settings = make_settings()
    owner_id, dataset_id = uuid4(), uuid4()
    impact = {"dataset": {"name": "Sales"}, "files": {"count": 2}}
    fingerprint = impact_fingerprint(impact)
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    token, expires_at = issue_impact_token(
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
        now=now,
    )

    assert expires_at == now + IMPACT_TOKEN_TTL
    assert verify_impact_token(
        token,
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
        now=now + timedelta(minutes=1),
    )
    assert not verify_impact_token(
        token,
        settings,
        owner_id=uuid4(),
        dataset_id=dataset_id,
        fingerprint=fingerprint,
        now=now,
    )
    assert not verify_impact_token(
        token,
        settings,
        owner_id=owner_id,
        dataset_id=uuid4(),
        fingerprint=fingerprint,
        now=now,
    )
    assert not verify_impact_token(
        token,
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=impact_fingerprint({"dataset": {"name": "Renamed"}}),
        now=now,
    )
    assert not verify_impact_token(
        token,
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
        now=expires_at + timedelta(seconds=1),
    )
    other_settings = Settings(
        _env_file=None,
        app_env="development",
        secret_key="a-different-test-only-signing-secret",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
    )
    assert not verify_impact_token(
        token,
        other_settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
        now=now,
    )


def test_impact_token_rejects_tampering_and_malformed_values() -> None:
    settings = make_settings()
    owner_id, dataset_id = uuid4(), uuid4()
    fingerprint = impact_fingerprint({"version_count": 1})
    token, _ = issue_impact_token(
        settings, owner_id=owner_id, dataset_id=dataset_id, fingerprint=fingerprint
    )

    assert not verify_impact_token(
        token + "x",
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
    )
    assert not verify_impact_token(
        "not-a-token",
        settings,
        owner_id=owner_id,
        dataset_id=dataset_id,
        fingerprint=fingerprint,
    )


def test_resource_impact_token_is_bound_to_type_id_owner_and_snapshot() -> None:
    settings = make_settings()
    owner_id, resource_id = uuid4(), uuid4()
    fingerprint = impact_fingerprint({"versions": [1, 2], "bytes": 100})
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    token, expires_at = issue_resource_impact_token(
        settings,
        owner_id=owner_id,
        resource_type="model",
        resource_id=resource_id,
        fingerprint=fingerprint,
        now=now,
    )

    assert expires_at == now + IMPACT_TOKEN_TTL
    assert verify_resource_impact_token(
        token,
        settings,
        owner_id=owner_id,
        resource_type="model",
        resource_id=resource_id,
        fingerprint=fingerprint,
        now=now + timedelta(minutes=1),
    )
    invalid_contexts = (
        {
            "owner_id": uuid4(),
            "resource_type": "model",
            "resource_id": resource_id,
            "fingerprint": fingerprint,
        },
        {
            "owner_id": owner_id,
            "resource_type": "experiment",
            "resource_id": resource_id,
            "fingerprint": fingerprint,
        },
        {
            "owner_id": owner_id,
            "resource_type": "model",
            "resource_id": uuid4(),
            "fingerprint": fingerprint,
        },
        {
            "owner_id": owner_id,
            "resource_type": "model",
            "resource_id": resource_id,
            "fingerprint": impact_fingerprint({"versions": [1], "bytes": 50}),
        },
    )
    for context in invalid_contexts:
        assert not verify_resource_impact_token(
            token,
            settings,
            **context,
            now=now,
        )
    assert not verify_resource_impact_token(
        token,
        settings,
        owner_id=owner_id,
        resource_type="model",
        resource_id=resource_id,
        fingerprint=fingerprint,
        now=expires_at + timedelta(seconds=1),
    )
    assert not verify_resource_impact_token(
        token + "x",
        settings,
        owner_id=owner_id,
        resource_type="model",
        resource_id=resource_id,
        fingerprint=fingerprint,
        now=now,
    )

"""Short-lived, owner-bound signatures for dataset deletion impact previews."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from mccarthy_api.core.settings import Settings

IMPACT_TOKEN_TTL = timedelta(minutes=5)
IMPACT_TOKEN_KEY_CONTEXT = b"mccarthy:dataset-deletion-impact:v1"
RESOURCE_IMPACT_TOKEN_KEY_CONTEXT = b"mccarthy:resource-deletion-impact:v1"


def _impact_signing_key(settings: Settings) -> bytes:
    """Derive a protocol-specific subkey instead of reusing SECRET_KEY directly."""
    master_key = settings.secret_key.get_secret_value().encode("utf-8")
    return hmac.new(master_key, IMPACT_TOKEN_KEY_CONTEXT, hashlib.sha256).digest()


def impact_fingerprint(impact: dict[str, object]) -> str:
    """Hash a canonical impact representation so any visible change invalidates confirmation."""
    encoded = json.dumps(
        impact, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def issue_impact_token(
    settings: Settings,
    *,
    owner_id: UUID,
    dataset_id: UUID,
    fingerprint: str,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Sign the owner, dataset, impact digest, and expiry using the application secret."""
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + IMPACT_TOKEN_TTL
    payload = {
        "v": 1,
        "owner": str(owner_id),
        "dataset": str(dataset_id),
        "fingerprint": fingerprint,
        "expires": int(expires_at.timestamp()),
    }
    payload_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("ascii")
    signature = hmac.new(
        _impact_signing_key(settings), encoded_payload.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{encoded_payload}.{signature}", expires_at


def verify_impact_token(
    token: str,
    settings: Settings,
    *,
    owner_id: UUID,
    dataset_id: UUID,
    fingerprint: str,
    now: datetime | None = None,
) -> bool:
    """Return false for malformed, forged, expired, cross-owner, or stale tokens."""
    try:
        encoded_payload, supplied_signature = token.split(".", maxsplit=1)
        expected_signature = hmac.new(
            _impact_signing_key(settings),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return False

        padded = encoded_payload + "=" * (-len(encoded_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        current_time = now or datetime.now(UTC)
        return (
            isinstance(payload, dict)
            and payload.get("v") == 1
            and payload.get("owner") == str(owner_id)
            and payload.get("dataset") == str(dataset_id)
            and payload.get("fingerprint") == fingerprint
            and isinstance(payload.get("expires"), int)
            and int(current_time.timestamp()) < payload["expires"]
        )
    except (ValueError, TypeError, UnicodeError, json.JSONDecodeError):
        return False


def _resource_impact_signing_key(settings: Settings) -> bytes:
    """Derive a separate subkey for experiment/model/version deletion previews."""
    master_key = settings.secret_key.get_secret_value().encode("utf-8")
    return hmac.new(master_key, RESOURCE_IMPACT_TOKEN_KEY_CONTEXT, hashlib.sha256).digest()


def issue_resource_impact_token(
    settings: Settings,
    *,
    owner_id: UUID,
    resource_type: str,
    resource_id: UUID,
    fingerprint: str,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Sign an owner, resource identity, impact digest and short expiry."""
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + IMPACT_TOKEN_TTL
    payload = {
        "v": 1,
        "owner": str(owner_id),
        "resource_type": resource_type,
        "resource": str(resource_id),
        "fingerprint": fingerprint,
        "expires": int(expires_at.timestamp()),
    }
    payload_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(payload_bytes).rstrip(b"=").decode("ascii")
    signature = hmac.new(
        _resource_impact_signing_key(settings), encoded_payload.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{encoded_payload}.{signature}", expires_at


def verify_resource_impact_token(
    token: str,
    settings: Settings,
    *,
    owner_id: UUID,
    resource_type: str,
    resource_id: UUID,
    fingerprint: str,
    now: datetime | None = None,
) -> bool:
    """Reject malformed, forged, expired, cross-owner, cross-resource or stale tokens."""
    try:
        encoded_payload, supplied_signature = token.split(".", maxsplit=1)
        expected_signature = hmac.new(
            _resource_impact_signing_key(settings),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected_signature):
            return False
        padded = encoded_payload + "=" * (-len(encoded_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        current_time = now or datetime.now(UTC)
        return (
            isinstance(payload, dict)
            and payload.get("v") == 1
            and payload.get("owner") == str(owner_id)
            and payload.get("resource_type") == resource_type
            and payload.get("resource") == str(resource_id)
            and payload.get("fingerprint") == fingerprint
            and isinstance(payload.get("expires"), int)
            and int(current_time.timestamp()) < payload["expires"]
        )
    except (ValueError, TypeError, UnicodeError, json.JSONDecodeError):
        return False

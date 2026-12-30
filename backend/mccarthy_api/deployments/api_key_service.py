"""Cryptographic primitives and lookup for deployment API keys (ADR-0002)."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from mccarthy_api.core.settings import Settings
from mccarthy_api.deployments.models import DeploymentAPIKey

API_KEY_PREFIX_HEX_LENGTH = 16
API_KEY_SECRET_HEX_LENGTH = 64
API_KEY_PATTERN = re.compile(
    rf"^mk_(?P<prefix>[0-9a-f]{{{API_KEY_PREFIX_HEX_LENGTH}}})_"
    rf"(?P<secret>[0-9a-f]{{{API_KEY_SECRET_HEX_LENGTH}}})$"
)


def generate_api_key(settings: Settings) -> tuple[str, str, bytes]:
    """Return a 256-bit key token, its public lookup prefix and peppered digest."""
    prefix = secrets.token_hex(API_KEY_PREFIX_HEX_LENGTH // 2)
    secret = secrets.token_hex(32)
    token = f"mk_{prefix}_{secret}"
    digest = digest_api_key(token, settings)
    return token, prefix, digest


def digest_api_key(token: str, settings: Settings) -> bytes:
    """HMAC the complete token with API_KEY_PEPPER, never SECRET_KEY."""
    pepper = settings.api_key_pepper.get_secret_value().encode("utf-8")
    return hmac.new(pepper, token.encode("ascii"), hashlib.sha256).digest()


def authenticate_deployment_api_key(
    db: Session,
    token: str,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> DeploymentAPIKey | None:
    """Resolve a valid key by prefix and constant-time HMAC comparison.

    This deliberately performs a database lookup on every call so revocation and
    rotation take effect immediately; there is no process-local authorization cache.
    """
    match = API_KEY_PATTERN.fullmatch(token)
    if match is None:
        return None

    record = db.scalar(
        select(DeploymentAPIKey).where(DeploymentAPIKey.prefix == match.group("prefix"))
    )
    if record is None:
        return None

    expected = digest_api_key(token, settings)
    if not hmac.compare_digest(record.key_digest, expected):
        return None

    current_time = now or datetime.now(UTC)
    if record.revoked_at is not None:
        return None
    if record.expires_at is not None and record.expires_at <= current_time:
        return None
    return record


def api_key_status(record: DeploymentAPIKey, *, now: datetime | None = None) -> str:
    """Return safe display status without changing the underlying record."""
    if record.revoked_at is not None:
        return "revoked"
    current_time = now or datetime.now(UTC)
    if record.expires_at is None:
        return "active"
    if record.expires_at <= current_time:
        return "expired"
    return "grace"

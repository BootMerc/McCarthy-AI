"""Session-bound CSRF token derivation and verification."""

from __future__ import annotations

import hashlib
import hmac

from pydantic import SecretStr


def create_csrf_token(session_token: str, secret_key: SecretStr) -> str:
    """Derive a deterministic token scoped to one opaque session token."""
    key = secret_key.get_secret_value().encode("utf-8")
    try:
        token_bytes = session_token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("Session tokens must be ASCII.") from exc
    return hmac.new(key, token_bytes, hashlib.sha256).hexdigest()


def verify_csrf_token(session_token: str, supplied: str | None, secret_key: SecretStr) -> bool:
    """Constant-time comparison; malformed or missing tokens always fail."""
    if not isinstance(supplied, str) or len(supplied) != 64:
        return False
    try:
        expected = create_csrf_token(session_token, secret_key)
    except ValueError:
        return False
    return hmac.compare_digest(expected, supplied)

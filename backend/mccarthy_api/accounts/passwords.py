"""Password policy and Argon2id operations for Phase 2 authentication."""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from importlib.resources import files

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PASSWORD_MIN_CODEPOINTS = 15
PASSWORD_MAX_CODEPOINTS = 128
BLOCKLIST_VERSION = "mccarthy-curated-2026-12-18-v1"
_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=19 * 1024,
    parallelism=1,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


class PasswordPolicyError(ValueError):
    """A password does not satisfy the account password policy."""


def normalize_password(password: str) -> str:
    """Apply NFC only; spaces and letter case are intentionally preserved."""
    normalized = unicodedata.normalize("NFC", password)
    try:
        normalized.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise PasswordPolicyError("Password contains invalid Unicode.") from exc
    length = len(normalized)
    if not PASSWORD_MIN_CODEPOINTS <= length <= PASSWORD_MAX_CODEPOINTS:
        raise PasswordPolicyError(
            f"Password must contain {PASSWORD_MIN_CODEPOINTS} to "
            f"{PASSWORD_MAX_CODEPOINTS} Unicode characters."
        )
    return normalized


@lru_cache(maxsize=1)
def _common_passwords() -> frozenset[str]:
    content = (
        files("mccarthy_api.accounts").joinpath("common_passwords.txt").read_text(encoding="utf-8")
    )
    return frozenset(line.strip() for line in content.splitlines() if line.strip())


def validate_new_password(password: str) -> str:
    """Normalize and reject a locally listed common password."""
    normalized = normalize_password(password)
    if normalized.casefold() in _common_passwords():
        raise PasswordPolicyError("Choose a less common password.")
    return normalized


def hash_password(password: str) -> str:
    """Validate and hash a password using the approved Argon2id baseline."""
    try:
        return _HASHER.hash(validate_new_password(password))
    except UnicodeEncodeError as exc:
        raise PasswordPolicyError("Password contains invalid Unicode.") from exc


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify using the same NFC and length rules used during registration."""
    try:
        normalized = normalize_password(password)
        return _HASHER.verify(encoded_hash, normalized)
    except (
        PasswordPolicyError,
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
        UnicodeEncodeError,
    ):
        return False


def needs_rehash(encoded_hash: str) -> bool:
    """Return whether a successful login should upgrade the stored hash."""
    try:
        return _HASHER.check_needs_rehash(encoded_hash)
    except (InvalidHashError, VerificationError):
        return True


def rehash_password(password: str) -> str:
    """Re-hash a previously verified password using current parameters."""
    try:
        return _HASHER.hash(normalize_password(password))
    except UnicodeEncodeError as exc:
        raise PasswordPolicyError("Password contains invalid Unicode.") from exc


def dummy_password_hash() -> str:
    """Return a process-local dummy hash for unknown-account login verification."""
    # Generated once per process; callers verify against it for unknown emails.
    return _DUMMY_HASH


_DUMMY_HASH = _HASHER.hash("mccarthy-dummy-password-never-used-2026")

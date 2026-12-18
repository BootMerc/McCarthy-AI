"""PostgreSQL-backed opaque browser-session lifecycle services."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from starlette.responses import Response

from mccarthy_api.accounts.models import UserSession
from mccarthy_api.core.settings import Settings


@dataclass(frozen=True, slots=True)
class SessionCredential:
    """Raw cookie token returned once to the caller; never persisted."""

    token: str
    record: UserSession


def token_digest(token: str) -> bytes:
    """Return the fixed-size database digest for an opaque session token."""
    try:
        encoded = token.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("Session tokens must be ASCII.") from exc
    return hashlib.sha256(encoded).digest()


def create_session(
    db: Session,
    settings: Settings,
    *,
    user_id: UUID | None = None,
    remember_me: bool = False,
    now: datetime | None = None,
) -> SessionCredential:
    """Create an authenticated or anonymous session and return its raw cookie token."""
    if user_id is None and remember_me:
        raise ValueError("Anonymous sessions cannot use remember me.")
    current = now or datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    if user_id is None:
        idle = timedelta(minutes=settings.anonymous_session_idle_timeout_minutes)
        absolute = timedelta(minutes=settings.anonymous_session_absolute_timeout_minutes)
    else:
        idle_minutes = (
            settings.session_remembered_idle_timeout_minutes
            if remember_me
            else settings.session_idle_timeout_minutes
        )
        idle = timedelta(minutes=idle_minutes)
        absolute = timedelta(hours=settings.session_absolute_timeout_hours)
    record = UserSession(
        user_id=user_id,
        token_hash=token_digest(token),
        remember_me=remember_me,
        created_at=current,
        last_seen_at=current,
        idle_expires_at=current + idle,
        absolute_expires_at=current + absolute,
    )
    db.add(record)
    db.flush()
    return SessionCredential(token=token, record=record)


def get_session(
    db: Session,
    settings: Settings,
    token: str | None,
    *,
    require_user: bool = False,
    now: datetime | None = None,
) -> UserSession | None:
    """Resolve a cookie token, reject expired/revoked rows, and coalesce activity writes."""
    if not token:
        return None
    try:
        digest = token_digest(token)
    except ValueError:
        return None
    current = now or datetime.now(UTC)
    record = db.scalar(select(UserSession).where(UserSession.token_hash == digest))
    if record is None or record.revoked_at is not None:
        return None
    if require_user and record.user_id is None:
        return None
    # Coalesced writes can make last_seen_at stale by at most one write interval.
    tolerance = timedelta(seconds=settings.session_activity_write_interval_seconds)
    if current >= record.absolute_expires_at or current > record.idle_expires_at + tolerance:
        return None
    if current - record.last_seen_at >= tolerance:
        idle_minutes = (
            settings.anonymous_session_idle_timeout_minutes
            if record.user_id is None
            else (
                settings.session_remembered_idle_timeout_minutes
                if record.remember_me
                else settings.session_idle_timeout_minutes
            )
        )
        record.last_seen_at = current
        record.idle_expires_at = min(
            current + timedelta(minutes=idle_minutes), record.absolute_expires_at
        )
        db.flush()
    return record


def rotate_to_authenticated(
    db: Session,
    settings: Settings,
    anonymous: UserSession,
    user_id: UUID,
    *,
    remember_me: bool,
    now: datetime | None = None,
) -> SessionCredential:
    """Revoke the anonymous session before creating a fresh authenticated session."""
    if anonymous.user_id is not None or anonymous.revoked_at is not None:
        raise ValueError("A live anonymous session is required for login rotation.")
    anonymous.revoked_at = now or datetime.now(UTC)
    db.flush()
    return create_session(db, settings, user_id=user_id, remember_me=remember_me, now=now)


def revoke_current(db: Session, record: UserSession, *, now: datetime | None = None) -> None:
    """Revoke only the selected browser session."""
    if record.revoked_at is None:
        record.revoked_at = now or datetime.now(UTC)
        db.flush()


def revoke_all(db: Session, user_id: UUID, *, now: datetime | None = None) -> int:
    """Revoke every active session belonging to an account, including the current one."""
    count = db.scalar(
        select(func.count())
        .select_from(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    )
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now or datetime.now(UTC))
    )
    db.flush()
    return int(count or 0)


def session_cookie_name(settings: Settings) -> str:
    return "__Host-mccarthy_session" if settings.is_production else "mccarthy_session"


def set_session_cookie(
    response: Response,
    settings: Settings,
    credential: SessionCredential,
) -> None:
    """Set a host-only HttpOnly cookie with the approved environment-specific attributes."""
    max_age = None
    expires = None
    if credential.record.remember_me:
        max_age = max(
            0, int((credential.record.absolute_expires_at - datetime.now(UTC)).total_seconds())
        )
        expires = credential.record.absolute_expires_at
    response.set_cookie(
        key=session_cookie_name(settings),
        value=credential.token,
        max_age=max_age,
        expires=expires,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Expire the host-only session cookie using the same attributes."""
    response.delete_cookie(
        key=session_cookie_name(settings),
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )

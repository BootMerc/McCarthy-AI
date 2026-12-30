"""Default-deny request authentication and CSRF dependencies."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from mccarthy_api.accounts.csrf import verify_csrf_token
from mccarthy_api.accounts.models import User, UserSession
from mccarthy_api.accounts.sessions import get_session, session_cookie_name
from mccarthy_api.core.database import get_db

PUBLIC_ENDPOINTS = frozenset(
    {
        ("GET", "/health/live"),
        ("GET", "/health/ready"),
        ("GET", "/auth/csrf"),
        ("POST", "/auth/register"),
        ("POST", "/auth/login"),
    }
)
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
HEALTH_ENDPOINTS = frozenset({("GET", "/health/live"), ("GET", "/health/ready")})


def _is_public_inference_request(method: str, path: str) -> bool:
    """Match only the versioned prediction route; its handler authenticates an API key."""
    if method.upper() != "POST":
        return False
    parts = path.strip("/").split("/")
    if len(parts) != 4 or parts[0] != "v1" or parts[1] != "deployments" or parts[3] != "predict":
        return False
    try:
        UUID(parts[2])
    except ValueError:
        return False
    return True


def _csrf_invalid() -> HTTPException:
    return HTTPException(
        status_code=403,
        detail={
            "code": "csrf_invalid",
            "message": "The CSRF token is missing or invalid.",
        },
    )


def enforce_request_security(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Allow only the explicit public allowlist; authenticate every other route."""
    settings = request.app.state.settings
    endpoint = (request.method.upper(), request.url.path)
    # Health checks must remain usable when PostgreSQL is unavailable; readiness
    # performs its own dependency probes and liveness does not contact dependencies.
    if endpoint in HEALTH_ENDPOINTS:
        return

    # This single public endpoint deliberately ignores browser cookies and CSRF state. The
    # route itself requires a deployment-scoped Bearer API key on every request.
    if _is_public_inference_request(*endpoint):
        return

    is_public = endpoint in PUBLIC_ENDPOINTS
    raw_token = request.cookies.get(session_cookie_name(settings))
    session = get_session(db, settings, raw_token)

    if is_public:
        if endpoint[0] in UNSAFE_METHODS:
            if session is None or raw_token is None:
                raise _csrf_invalid()
            if endpoint[1] in {"/auth/register", "/auth/login"} and session.user_id is not None:
                raise _csrf_invalid()
            supplied = request.headers.get("X-CSRF-Token")
            if not verify_csrf_token(raw_token, supplied, settings.secret_key):
                raise _csrf_invalid()
            request.state.auth_session = session
        return

    if session is None or session.user_id is None:
        raise HTTPException(status_code=401)
    if endpoint[0] in UNSAFE_METHODS:
        supplied = request.headers.get("X-CSRF-Token")
        if raw_token is None or not verify_csrf_token(raw_token, supplied, settings.secret_key):
            raise _csrf_invalid()

    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(status_code=401)

    # Persist coalesced activity updates for every successful authenticated request.
    db.commit()
    request.state.auth_session = session
    request.state.current_user = user


def get_current_user(request: Request) -> User:
    """Return the identity established by the default-deny request dependency."""
    user = getattr(request.state, "current_user", None)
    if not isinstance(user, User):
        raise HTTPException(status_code=401)
    return user


def get_current_session(request: Request) -> UserSession:
    """Return the validated server-side session established for this request."""
    session = getattr(request.state, "auth_session", None)
    if not isinstance(session, UserSession) or session.user_id is None:
        raise HTTPException(status_code=401)
    return session

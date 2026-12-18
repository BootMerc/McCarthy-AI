"""Browser authentication and narrow account-settings API."""

from __future__ import annotations

import re
import time
import unicodedata
from datetime import datetime
from typing import Annotated, NoReturn, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from redis import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from mccarthy_api.accounts.csrf import create_csrf_token
from mccarthy_api.accounts.dependencies import get_current_session, get_current_user
from mccarthy_api.accounts.models import User, UserSession
from mccarthy_api.accounts.passwords import (
    PasswordPolicyError,
    dummy_password_hash,
    hash_password,
    needs_rehash,
    rehash_password,
    verify_password,
)
from mccarthy_api.accounts.rate_limits import (
    AuthRateLimiter,
    RateLimiterUnavailable,
    progressive_backoff_seconds,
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
from mccarthy_api.core.database import get_db
from mccarthy_api.core.settings import Settings

router = APIRouter(prefix="/auth", tags=["authentication"])
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
REGISTRATION_MESSAGE = (
    "If this email address was available, account setup is complete. Continue to sign in."
)


class UserResponse(BaseModel):
    """Public account fields; password hashes and session tokens are never serialized."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str
    created_at: datetime


class MessageResponse(BaseModel):
    message: str


class SessionRevocationResponse(BaseModel):
    message: str
    sessions_revoked: int


class CsrfResponse(BaseModel):
    csrf_token: str


def _normalise_email(value: str) -> str:
    email = value.strip().lower()
    if not 3 <= len(email) <= 254 or not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("Enter a valid email address.")
    return email


def _normalise_display_name(value: str) -> str:
    name = value.strip()
    if not 4 <= len(name) <= 50:
        raise ValueError("Display name must contain 4 to 50 characters.")
    for character in name:
        category = unicodedata.category(character)
        if category[0] not in {"L", "M", "N", "P", "S"} and category != "Zs":
            raise ValueError("Display name contains an unsupported character.")
    return name


class RegistrationRequest(BaseModel):
    email: str = Field(min_length=1, max_length=512)
    display_name: str = Field(min_length=1, max_length=1024)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        return _normalise_display_name(value)


class LoginRequest(BaseModel):
    email: str = Field(min_length=1, max_length=512)
    password: str = Field(min_length=1, max_length=1024)
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalise_email(value)


class ProfileUpdateRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=1024)

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str) -> str:
        return _normalise_display_name(value)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _rate_limiter(request: Request, settings: Settings) -> AuthRateLimiter:
    redis_client = cast(Redis, request.app.state.redis)
    return AuthRateLimiter(redis_client, settings)


def _client_ip(request: Request, settings: Settings) -> str:
    peer = request.client.host if request.client is not None else None
    try:
        return resolve_client_ip(peer, request.headers.get("X-Forwarded-For"), settings)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "invalid_client_address",
                "message": "The client address is invalid.",
            },
        ) from exc


def _rate_limit_error(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail={
            "code": "rate_limited",
            "message": "Too many attempts. Try again later.",
        },
        headers={"Retry-After": str(max(1, retry_after))},
    )


def _raise_rate_limiter_unavailable(exc: RateLimiterUnavailable) -> NoReturn:
    raise HTTPException(
        status_code=503,
        detail={
            "code": "authentication_throttling_unavailable",
            "message": "Authentication is temporarily unavailable. Try again later.",
        },
    ) from exc


@router.get("/csrf", response_model=CsrfResponse)
def csrf_bootstrap(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> CsrfResponse:
    """Create or reuse an anonymous session and return its in-memory CSRF token."""
    settings = _settings(request)
    raw_token = request.cookies.get(session_cookie_name(settings))
    session = get_session(db, settings, raw_token)
    if session is None or raw_token is None:
        credential = create_session(db, settings)
        raw_token = credential.token
        set_session_cookie(response, settings, credential)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return CsrfResponse(csrf_token=create_csrf_token(raw_token, settings.secret_key))


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def register(
    payload: RegistrationRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    """Register without signing in and conceal whether a normalized email already exists."""
    settings = _settings(request)
    limiter = _rate_limiter(request, settings)
    try:
        ip_result, email_result = limiter.record_registration_attempt(
            payload.email, _client_ip(request, settings)
        )
    except RateLimiterUnavailable as exc:
        _raise_rate_limiter_unavailable(exc)
    if not ip_result.allowed or not email_result.allowed:
        raise _rate_limit_error(max(ip_result.retry_after, email_result.retry_after))

    try:
        encoded_password = hash_password(payload.password)
    except PasswordPolicyError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "password_policy_error", "message": str(exc)},
        ) from exc

    existing = db.scalar(select(User.id).where(User.email == payload.email))
    if existing is None:
        db.add(
            User(
                email=payload.email,
                display_name=payload.display_name,
                password_hash=encoded_password,
            )
        )
        try:
            db.commit()
        except IntegrityError as exc:
            # The unique constraint resolves concurrent registrations for the same address.
            db.rollback()
            constraint_name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint_name != "uq_users_email":
                raise
    else:
        db.rollback()
    response.headers["Cache-Control"] = "no-store"
    return MessageResponse(message=REGISTRATION_MESSAGE)


@router.post("/login", response_model=UserResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    """Verify credentials generically and rotate the anonymous session on success."""
    settings = _settings(request)
    limiter = _rate_limiter(request, settings)
    client_ip = _client_ip(request, settings)
    try:
        email_result, ip_result = limiter.check_login(payload.email, client_ip)
    except RateLimiterUnavailable as exc:
        _raise_rate_limiter_unavailable(exc)
    if not email_result.allowed or not ip_result.allowed:
        raise _rate_limit_error(max(email_result.retry_after, ip_result.retry_after))

    user = db.scalar(select(User).where(User.email == payload.email))
    encoded_hash = user.password_hash if user is not None else dummy_password_hash()
    valid_password = verify_password(payload.password, encoded_hash)
    if user is None or not valid_password:
        try:
            failed_email, failed_ip = limiter.record_login_failure(payload.email, client_ip)
        except RateLimiterUnavailable as exc:
            _raise_rate_limiter_unavailable(exc)
        delay = progressive_backoff_seconds(max(failed_email.count, failed_ip.count), settings)
        if delay:
            time.sleep(delay)
        raise HTTPException(
            status_code=401,
            detail={
                "code": "invalid_credentials",
                "message": "Email or password is incorrect.",
            },
            headers={"Retry-After": str(delay)} if delay else None,
        )

    try:
        limiter.clear_login_email_failures(payload.email)
    except RateLimiterUnavailable as exc:
        _raise_rate_limiter_unavailable(exc)

    if needs_rehash(user.password_hash):
        user.password_hash = rehash_password(payload.password)
    anonymous = getattr(request.state, "auth_session", None)
    if not isinstance(anonymous, UserSession) or anonymous.user_id is not None:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "csrf_invalid",
                "message": "The CSRF token is missing or invalid.",
            },
        )
    credential = rotate_to_authenticated(
        db,
        settings,
        anonymous,
        user.id,
        remember_me=payload.remember_me,
    )
    db.commit()
    set_session_cookie(response, settings, credential)
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.get("/me", response_model=UserResponse)
def current_user(
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    session: Annotated[UserSession, Depends(get_current_session)],
) -> MessageResponse:
    revoke_current(db, session)
    db.commit()
    clear_session_cookie(response, _settings(request))
    response.headers["Cache-Control"] = "no-store"
    return MessageResponse(message="You have been signed out.")


@router.post("/logout-all", response_model=SessionRevocationResponse)
def logout_all(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> SessionRevocationResponse:
    count = revoke_all(db, user.id)
    db.commit()
    clear_session_cookie(response, _settings(request))
    response.headers["Cache-Control"] = "no-store"
    return SessionRevocationResponse(
        message="All sessions have been signed out.", sessions_revoked=count
    )


@router.patch("/profile", response_model=UserResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    user.display_name = payload.display_name
    db.commit()
    db.refresh(user)
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)


@router.patch("/password", response_model=MessageResponse)
def change_password(
    payload: PasswordChangeRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> MessageResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "current_password_invalid",
                "message": "The current password is incorrect.",
            },
        )
    try:
        user.password_hash = hash_password(payload.new_password)
    except PasswordPolicyError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "password_policy_error", "message": str(exc)},
        ) from exc
    count = revoke_all(db, user.id)
    db.commit()
    clear_session_cookie(response, _settings(request))
    response.headers["Cache-Control"] = "no-store"
    return MessageResponse(message=f"Password changed. {count} active sessions were signed out.")

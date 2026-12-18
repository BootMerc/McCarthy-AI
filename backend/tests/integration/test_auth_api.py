"""Real PostgreSQL and Redis integration coverage for the P2-CP3 authentication API."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv6Address
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.accounts.rate_limits import pseudonymize_email
from mccarthy_api.accounts.sessions import session_cookie_name
from mccarthy_api.app import create_app
from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = REPOSITORY_ROOT / "backend" / "migrations" / "alembic.ini"
PASSWORD = "a correct horse battery staple 2026"
NEW_PASSWORD = "another correct horse battery staple 2026"


def _new_client_ip() -> str:
    return str(IPv6Address(uuid4().int))


def _test_settings():
    """Use local HTTP cookie semantics while retaining the configured service URLs/secrets."""
    return get_settings().model_copy(
        update={"app_env": "development", "session_cookie_secure": False}
    )


def _bootstrap(client: TestClient) -> str:
    response = client.get("/auth/csrf")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["csrf_token"]
    assert len(token) == 64
    return token


def _register(client: TestClient, email: str, display_name: str) -> dict[str, str]:
    token = _bootstrap(client)
    response = client.post(
        "/auth/register",
        headers={"X-CSRF-Token": token},
        json={"email": email, "display_name": display_name, "password": PASSWORD},
    )
    assert response.status_code == 200
    return response.json()


def _login(
    client: TestClient,
    email: str,
    password: str = PASSWORD,
    *,
    remember_me: bool = False,
) -> TestClient:
    token = _bootstrap(client)
    response = client.post(
        "/auth/login",
        headers={"X-CSRF-Token": token},
        json={"email": email, "password": password, "remember_me": remember_me},
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == email
    cookie_header = response.headers.get("set-cookie", "").lower()
    assert "httponly" in cookie_header and "samesite=lax" in cookie_header
    if remember_me:
        assert "max-age=" in cookie_header and "expires=" in cookie_header
    else:
        assert "max-age=" not in cookie_header
    return client


def _cleanup(
    settings,
    email: str,
    client_ips: list[str],
    additional_emails: list[str] | None = None,
) -> None:
    engine = create_database_engine(settings)
    redis_client: Redis = Redis.from_url(settings.redis_url.get_secret_value())
    try:
        with Session(engine) as db:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.delete(user)
                db.commit()
        emails = [email, *(additional_emails or [])]
        email_keys = [pseudonymize_email(item, settings.auth_rate_limit_pepper) for item in emails]
        keys = [
            *[f"auth:register:email:{key}" for key in email_keys],
            *[f"auth:login:email:{key}" for key in email_keys],
            *[f"auth:register:ip:{ip}" for ip in client_ips],
            *[f"auth:login:ip:{ip}" for ip in client_ips],
            *[f"auth:login:ip-cooldown:{ip}" for ip in client_ips],
        ]
        redis_client.delete(*keys)
    finally:
        redis_client.close()
        engine.dispose()


def _prepare(settings) -> None:
    command.upgrade(Config(str(ALEMBIC_CONFIG)), "head")
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            assert connection.scalar(select(func.count()).select_from(User)) is not None
    finally:
        engine.dispose()


def test_register_duplicate_login_remember_profile_and_logout() -> None:
    settings = _test_settings()
    _prepare(settings)
    email = f"api-{uuid4().hex}@example.test"
    ip = _new_client_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8000)) as client:
            first = _register(client, email, "API Test User")
            anonymous_cookie = client.cookies.get(session_cookie_name(settings))
            assert anonymous_cookie is not None
            token = client.get("/auth/csrf").json()["csrf_token"]
            duplicate = client.post(
                "/auth/register",
                headers={"X-CSRF-Token": token},
                json={
                    "email": email.upper(),
                    "display_name": "Different Name",
                    "password": PASSWORD,
                },
            )
            assert duplicate.status_code == 200
            assert duplicate.json() == first
            assert client.get("/auth/me").status_code == 401

            _login(client, email, remember_me=True)
            cookie = client.cookies.get(session_cookie_name(settings))
            assert cookie is not None
            assert cookie != anonymous_cookie
            assert client.get("/auth/me").json()["display_name"] == "API Test User"

            csrf_token = client.get("/auth/csrf").json()["csrf_token"]
            updated = client.patch(
                "/auth/profile",
                headers={"X-CSRF-Token": csrf_token},
                json={"display_name": "Updated API User", "user_id": "another-account"},
            )
            assert updated.status_code == 200
            assert updated.json()["display_name"] == "Updated API User"
            assert updated.json()["email"] == email

            csrf_token = client.get("/auth/csrf").json()["csrf_token"]
            logged_out = client.post("/auth/logout", headers={"X-CSRF-Token": csrf_token})
            assert logged_out.status_code == 200
            assert client.get("/auth/me").status_code == 401
            assert f'{session_cookie_name(settings)}=""' in logged_out.headers.get("set-cookie", "")
    finally:
        _cleanup(settings, email, [ip])


def test_password_change_and_sign_out_everywhere_revoke_all_sessions() -> None:
    settings = _test_settings()
    _prepare(settings)
    email = f"password-{uuid4().hex}@example.test"
    first_ip, second_ip = _new_client_ip(), _new_client_ip()
    try:
        with (
            TestClient(create_app(settings=settings), client=(first_ip, 8001)) as first,
            TestClient(create_app(settings=settings), client=(second_ip, 8002)) as second,
        ):
            _register(first, email, "Password Test")
            _login(first, email)
            _login(second, email)

            csrf_token = first.get("/auth/csrf").json()["csrf_token"]
            changed = first.patch(
                "/auth/password",
                headers={"X-CSRF-Token": csrf_token},
                json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            )
            assert changed.status_code == 200
            assert first.get("/auth/me").status_code == 401
            assert second.get("/auth/me").status_code == 401

            _login(first, email, NEW_PASSWORD)
            _login(second, email, NEW_PASSWORD)
            csrf_token = first.get("/auth/csrf").json()["csrf_token"]
            revoked = first.post("/auth/logout-all", headers={"X-CSRF-Token": csrf_token})
            assert revoked.status_code == 200
            assert revoked.json()["sessions_revoked"] >= 2
            assert first.get("/auth/me").status_code == 401
            assert second.get("/auth/me").status_code == 401
    finally:
        _cleanup(settings, email, [first_ip, second_ip])


def test_login_errors_do_not_reveal_whether_an_email_exists() -> None:
    settings = _test_settings()
    _prepare(settings)
    email = f"known-{uuid4().hex}@example.test"
    unknown_email = f"unknown-{uuid4().hex}@example.test"
    first_ip, second_ip = _new_client_ip(), _new_client_ip()
    try:
        with (
            TestClient(create_app(settings=settings), client=(first_ip, 8006)) as known_client,
            TestClient(create_app(settings=settings), client=(second_ip, 8007)) as unknown_client,
        ):
            _register(known_client, email, "Known Account")
            known_token = _bootstrap(known_client)
            unknown_token = _bootstrap(unknown_client)
            known_failure = known_client.post(
                "/auth/login",
                headers={"X-CSRF-Token": known_token},
                json={"email": email, "password": "incorrect password"},
            )
            unknown_failure = unknown_client.post(
                "/auth/login",
                headers={"X-CSRF-Token": unknown_token},
                json={"email": unknown_email, "password": "incorrect password"},
            )

            assert known_failure.status_code == unknown_failure.status_code == 401
            for field in ("code", "message", "remedies"):
                assert (
                    known_failure.json()["error"][field] == unknown_failure.json()["error"][field]
                )
            assert known_failure.json()["error"]["code"] == "invalid_credentials"
            assert known_failure.headers["retry-after"] == unknown_failure.headers["retry-after"]
    finally:
        _cleanup(settings, email, [first_ip, second_ip], [unknown_email])


def test_concurrent_duplicate_registrations_have_identical_responses() -> None:
    settings = _test_settings()
    _prepare(settings)
    email = f"race-{uuid4().hex}@example.test"
    ips = [_new_client_ip(), _new_client_ip()]
    try:
        with (
            TestClient(create_app(settings=settings), client=(ips[0], 8003)) as first,
            TestClient(create_app(settings=settings), client=(ips[1], 8004)) as second,
        ):
            tokens = [_bootstrap(first), _bootstrap(second)]

            def submit(item: tuple[TestClient, str, str]) -> tuple[int, dict[str, str]]:
                client, token, name = item
                result = client.post(
                    "/auth/register",
                    headers={"X-CSRF-Token": token},
                    json={"email": email, "display_name": name, "password": PASSWORD},
                )
                return result.status_code, result.json()

            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(
                    executor.map(
                        submit,
                        [
                            (first, tokens[0], "Race Test One"),
                            (second, tokens[1], "Race Test Two"),
                        ],
                    )
                )

            assert results[0] == results[1]
            assert results[0][0] == 200

        engine = create_database_engine(settings)
        try:
            with Session(engine) as db:
                count = db.scalar(select(func.count()).select_from(User).where(User.email == email))
            assert count == 1
        finally:
            engine.dispose()
    finally:
        _cleanup(settings, email, ips)


def test_default_deny_and_csrf_reject_missing_or_wrong_tokens() -> None:
    settings = _test_settings()
    _prepare(settings)
    email = f"guard-{uuid4().hex}@example.test"
    ip = _new_client_ip()
    try:
        with TestClient(create_app(settings=settings), client=(ip, 8005)) as client:
            assert client.get("/health/live").status_code == 200
            assert client.get("/auth/me").status_code == 401
            assert client.post("/auth/logout").status_code == 401

            token = _bootstrap(client)
            missing = client.post(
                "/auth/register",
                json={"email": email, "display_name": "Guard Test", "password": PASSWORD},
            )
            wrong = client.post(
                "/auth/register",
                headers={"X-CSRF-Token": "0" * 64},
                json={"email": email, "display_name": "Guard Test", "password": PASSWORD},
            )
            assert missing.status_code == wrong.status_code == 403
            assert missing.json()["error"]["code"] == "csrf_invalid"
            assert wrong.json()["error"]["code"] == "csrf_invalid"

            registered = client.post(
                "/auth/register",
                headers={"X-CSRF-Token": token},
                json={"email": email, "display_name": "Guard Test", "password": PASSWORD},
            )
            assert registered.status_code == 200
            _login(client, email)
            rejected = client.patch(
                "/auth/profile",
                headers={"X-CSRF-Token": "wrong"},
                json={"display_name": "Changed Name"},
            )
            assert rejected.status_code == 403
            assert rejected.json()["error"]["code"] == "csrf_invalid"
    finally:
        _cleanup(settings, email, [ip])

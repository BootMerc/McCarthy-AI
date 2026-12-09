"""Synchronous database engine and request-scoped session lifecycle."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from mccarthy_api.core.database import (
    create_database_engine,
    create_session_factory,
    get_db,
)
from mccarthy_api.core.settings import Settings


def make_settings() -> Settings:
    """Build valid development settings without reading the local .env file."""
    return Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
    )


def test_database_engine_uses_the_configured_psycopg_url() -> None:
    engine = create_database_engine(make_settings())
    try:
        assert isinstance(engine, Engine)
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.url.host == "localhost"
        assert engine.url.database == "mccarthy"
    finally:
        engine.dispose()


def test_session_factory_creates_synchronous_sqlalchemy_sessions() -> None:
    engine = create_database_engine(make_settings())
    try:
        session = create_session_factory(engine)()
        try:
            assert isinstance(session, Session)
        finally:
            session.close()
    finally:
        engine.dispose()


class SessionContext:
    """Small context manager used to observe dependency cleanup without a live database."""

    def __init__(self) -> None:
        self.closed = False

    def __enter__(self) -> SessionContext:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.closed = True


def make_request(session_context: SessionContext) -> Request:
    """Build only the ASGI request state consumed by ``get_db``."""

    def session_factory() -> SessionContext:
        return session_context

    state = SimpleNamespace(session_factory=session_factory)
    app = SimpleNamespace(state=state)
    return cast(Request, SimpleNamespace(app=app))


def test_request_session_is_closed_after_success() -> None:
    session_context = SessionContext()
    dependency = get_db(make_request(session_context))

    assert next(dependency) is session_context
    with pytest.raises(StopIteration):
        next(dependency)
    assert session_context.closed


def test_request_session_is_closed_after_an_exception() -> None:
    session_context = SessionContext()
    dependency = get_db(make_request(session_context))

    assert next(dependency) is session_context
    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))
    assert session_context.closed

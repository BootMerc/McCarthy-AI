"""Synchronous SQLAlchemy engine and request-scoped sessions (ADR-0012, ADR-0013)."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from mccarthy_api.core.settings import Settings


class Base(DeclarativeBase):
    """Shared metadata for backend-owned SQLAlchemy models and Alembic migrations."""


def create_database_engine(settings: Settings) -> Engine:
    """Create the process-wide synchronous psycopg engine without opening a connection."""
    return create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create sessions that leave transaction commits explicit in the service layer."""
    return sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield one session per request and close it on success or failure.

    Services own transaction boundaries; this dependency only manages the session lifetime.
    """
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    with session_factory() as session:
        yield session

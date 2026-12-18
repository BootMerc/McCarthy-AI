"""PostgreSQL integration checks for opaque browser-session services."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select

from mccarthy_api.accounts.models import User, UserSession
from mccarthy_api.accounts.sessions import (
    create_session,
    get_session,
    revoke_all,
    revoke_current,
    rotate_to_authenticated,
    token_digest,
)
from mccarthy_api.core.database import create_database_engine, create_session_factory
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = REPOSITORY_ROOT / "backend" / "migrations" / "alembic.ini"


def test_postgres_session_lifecycle_stores_only_digest_and_rejects_wrong_or_anonymous_tokens() -> (
    None
):
    settings = get_settings()
    command.upgrade(Config(str(ALEMBIC_CONFIG)), "head")
    engine = create_database_engine(settings)
    session_factory = create_session_factory(engine)
    email = f"session-{uuid4().hex}@example.test"
    try:
        with session_factory() as db:
            transaction = db.begin()
            try:
                user = User(
                    email=email,
                    display_name="Session Test",
                    password_hash="$argon2id$integration-placeholder",
                )
                db.add(user)
                db.flush()

                anonymous = create_session(db, settings)
                assert get_session(db, settings, anonymous.token, require_user=True) is None

                authenticated = rotate_to_authenticated(
                    db, settings, anonymous.record, user.id, remember_me=False
                )
                stored = db.scalar(
                    select(UserSession).where(
                        UserSession.token_hash == token_digest(authenticated.token)
                    )
                )
                assert stored is not None
                assert stored.token_hash == token_digest(authenticated.token)
                assert authenticated.token.encode("ascii") not in stored.token_hash
                assert get_session(db, settings, "not-the-cookie", require_user=True) is None
                assert get_session(db, settings, anonymous.token, require_user=True) is None
                assert get_session(db, settings, authenticated.token, require_user=True) is not None

                second = create_session(db, settings, user_id=user.id)
                revoke_current(db, stored)
                assert get_session(db, settings, authenticated.token, require_user=True) is None
                assert revoke_all(db, user.id) == 1
                assert get_session(db, settings, second.token, require_user=True) is None
            finally:
                transaction.rollback()
    finally:
        engine.dispose()

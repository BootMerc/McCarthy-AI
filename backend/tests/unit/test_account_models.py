"""Account and browser-session schema contracts for P2-CP1."""

from __future__ import annotations

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from mccarthy_api.accounts.models import User, UserSession


def test_user_table_has_normalized_unique_email_and_bounded_profile_fields() -> None:
    table = User.__table__
    columns = table.c

    assert columns.email.type.length == 254
    assert columns.display_name.type.length == 50
    assert columns.password_hash.type.length == 512
    assert columns.email.nullable is False
    assert columns.display_name.nullable is False
    assert columns.password_hash.nullable is False
    assert any(constraint.name == "uq_users_email" for constraint in table.constraints)
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_users_email_normalized",
        "ck_users_display_name_length",
        "ck_users_password_hash_nonempty",
    }


def test_user_sessions_allow_anonymous_and_authenticated_rows() -> None:
    table = UserSession.__table__
    columns = table.c
    user_foreign_key = next(iter(columns.user_id.foreign_keys))

    assert columns.user_id.nullable is True
    assert user_foreign_key.target_fullname == "users.id"
    assert user_foreign_key.ondelete == "CASCADE"
    assert user_foreign_key.constraint.name == "fk_user_sessions_user_id_users"
    assert columns.token_hash.type.length == 32
    assert columns.remember_me.nullable is False
    assert columns.revoked_at.nullable is True
    assert any(constraint.name == "uq_user_sessions_token_hash" for constraint in table.constraints)
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_user_sessions_token_hash_length",
        "ck_user_sessions_idle_before_absolute",
        "ck_user_sessions_absolute_after_created",
        "ck_user_sessions_anonymous_not_remembered",
    }


def test_user_sessions_have_an_active_user_lookup_index() -> None:
    indexes = {index.name: index for index in UserSession.__table__.indexes}
    assert "ix_user_sessions_active_by_user" in indexes
    active_index = indexes["ix_user_sessions_active_by_user"]
    assert [column.name for column in active_index.columns] == ["user_id", "revoked_at"]
    assert str(active_index.dialect_options["postgresql"]["where"]) == (
        "user_id IS NOT NULL AND revoked_at IS NULL"
    )


def test_postgresql_schema_uses_server_timestamps_and_required_constraints() -> None:
    user_sql = str(CreateTable(User.__table__).compile(dialect=postgresql.dialect()))
    session_sql = str(CreateTable(UserSession.__table__).compile(dialect=postgresql.dialect()))

    assert "DEFAULT now() NOT NULL" in user_sql
    assert "email = lower(btrim(email))" in user_sql
    assert "char_length(display_name) BETWEEN 4 AND 50" in user_sql
    assert "octet_length(token_hash) = 32" in session_sql
    assert "user_id IS NOT NULL OR remember_me = false" in session_sql
    assert "ON DELETE CASCADE" in session_sql

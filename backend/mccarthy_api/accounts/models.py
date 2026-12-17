"""Account and browser-session persistence models (ADR-0001, ADR-0007)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from mccarthy_api.core.database import Base


class User(Base):
    """A McCarthy AI account, identified by its normalized email address."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "email = lower(btrim(email)) AND char_length(email) BETWEEN 3 AND 254",
            name="ck_users_email_normalized",
        ),
        CheckConstraint(
            "display_name = btrim(display_name) AND char_length(display_name) BETWEEN 4 AND 50",
            name="ck_users_display_name_length",
        ),
        CheckConstraint("char_length(password_hash) > 0", name="ck_users_password_hash_nonempty"),
        UniqueConstraint("email", name="uq_users_email"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UserSession(Base):
    """A hashed browser-session token for either an anonymous or authenticated browser."""

    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="ck_user_sessions_token_hash_length"),
        CheckConstraint(
            "idle_expires_at <= absolute_expires_at", name="ck_user_sessions_idle_before_absolute"
        ),
        CheckConstraint(
            "absolute_expires_at > created_at", name="ck_user_sessions_absolute_after_created"
        ),
        CheckConstraint(
            "user_id IS NOT NULL OR remember_me = false",
            name="ck_user_sessions_anonymous_not_remembered",
        ),
        UniqueConstraint("token_hash", name="uq_user_sessions_token_hash"),
        ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_sessions_user_id_users", ondelete="CASCADE"
        ),
        Index(
            "ix_user_sessions_active_by_user",
            "user_id",
            "revoked_at",
            postgresql_where=text("user_id IS NOT NULL AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    remember_me: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

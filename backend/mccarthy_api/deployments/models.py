"""Owner-scoped deployments bound to immutable registered model versions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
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


class Deployment(Base):
    """A named, owner-bound deployment of one immutable model version."""

    __tablename__ = "deployments"
    __table_args__ = (
        CheckConstraint(
            "name = btrim(name) AND char_length(name) BETWEEN 1 AND 120",
            name="ck_deployments_name_length",
        ),
        CheckConstraint(
            "status IN ('inactive', 'active', 'failed')",
            name="ck_deployments_status",
        ),
        ForeignKeyConstraint(
            ["model_version_id", "owner_id"],
            ["model_versions.id", "model_versions.owner_id"],
            name="fk_deployments_model_version_owner",
            ondelete="CASCADE",
        ),
        UniqueConstraint("id", "owner_id", name="uq_deployments_id_owner"),
        Index("ix_deployments_owner_updated", "owner_id", "updated_at", "id"),
        Index(
            "uq_deployments_owner_name_ci",
            "owner_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    model_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="inactive", server_default=text("'inactive'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DeploymentAPIKey(Base):
    """A deployment-scoped API key; only its peppered digest is persisted."""

    __tablename__ = "deployment_api_keys"
    __table_args__ = (
        CheckConstraint("prefix ~ '^[0-9a-f]{16}$'", name="ck_deployment_api_keys_prefix"),
        CheckConstraint(
            "octet_length(key_digest) = 32", name="ck_deployment_api_keys_digest_length"
        ),
        CheckConstraint(
            "label = btrim(label) AND char_length(label) BETWEEN 1 AND 80",
            name="ck_deployment_api_keys_label_length",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="ck_deployment_api_keys_expiry_after_creation",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="ck_deployment_api_keys_revocation_after_creation",
        ),
        CheckConstraint(
            "rotated_from_id IS NULL OR rotated_from_id <> id",
            name="ck_deployment_api_keys_not_self_rotated",
        ),
        ForeignKeyConstraint(
            ["deployment_id", "owner_id"],
            ["deployments.id", "deployments.owner_id"],
            name="fk_deployment_api_keys_deployment_owner",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["rotated_from_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_keys_rotated_from_same_deployment",
            ondelete="CASCADE",
        ),
        UniqueConstraint("id", "deployment_id", "owner_id", name="uq_deployment_api_keys_identity"),
        UniqueConstraint("prefix", name="uq_deployment_api_keys_prefix"),
        UniqueConstraint("rotated_from_id", name="uq_deployment_api_keys_successor"),
        Index(
            "ix_deployment_api_keys_deployment_created", "deployment_id", "owner_id", "created_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    deployment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_digest: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rotated_from_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class DeploymentAPIKeyEvent(Base):
    """Append-only lifecycle activity for deployment keys; never stores key material."""

    __tablename__ = "deployment_api_key_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created', 'revoked', 'rotated')",
            name="ck_deployment_api_key_events_type",
        ),
        CheckConstraint(
            "event_type <> 'rotated' OR related_api_key_id IS NOT NULL",
            name="ck_deployment_api_key_events_rotation_target",
        ),
        ForeignKeyConstraint(
            ["api_key_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_key_events_key_identity",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["related_api_key_id", "deployment_id", "owner_id"],
            [
                "deployment_api_keys.id",
                "deployment_api_keys.deployment_id",
                "deployment_api_keys.owner_id",
            ],
            name="fk_deployment_api_key_events_related_key_identity",
            ondelete="CASCADE",
        ),
        Index(
            "ix_deployment_api_key_events_deployment_created",
            "deployment_id",
            "owner_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    deployment_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    api_key_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    related_api_key_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

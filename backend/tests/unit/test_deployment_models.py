"""PostgreSQL schema contracts for owner-scoped model deployments."""

from __future__ import annotations

from typing import Any

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from mccarthy_api.deployments.models import Deployment, DeploymentAPIKey, DeploymentAPIKeyEvent
from mccarthy_api.registry.models import ModelVersion


def test_deployment_binds_to_an_owner_matching_immutable_model_version() -> None:
    deployment_table: Any = Deployment.__table__
    version_table: Any = ModelVersion.__table__
    constraints = {
        constraint.name: constraint
        for constraint in deployment_table.constraints
        if constraint.name
    }
    assert constraints["fk_deployments_model_version_owner"].ondelete == "CASCADE"
    assert constraints["uq_deployments_id_owner"]
    assert {
        "ck_deployments_name_length",
        "ck_deployments_status",
    } <= set(constraints)
    assert {constraint.name for constraint in version_table.constraints if constraint.name} >= {
        "uq_model_versions_id_owner"
    }


def test_deployment_names_are_unique_per_owner_case_insensitively() -> None:
    deployment_table: Any = Deployment.__table__
    index = next(
        item for item in deployment_table.indexes if item.name == "uq_deployments_owner_name_ci"
    )
    sql = str(CreateIndex(index).compile(dialect=postgresql.dialect()))  # type: ignore[no-untyped-call]

    assert index.unique is True
    assert "lower(name)" in sql


def test_deployment_table_compiles_with_owner_safe_version_cascade() -> None:
    deployment_table: Any = Deployment.__table__
    sql = str(CreateTable(deployment_table).compile(dialect=postgresql.dialect()))  # type: ignore[no-untyped-call]

    assert "FOREIGN KEY(model_version_id, owner_id)" in sql
    assert "REFERENCES model_versions (id, owner_id)" in sql
    assert "ON DELETE CASCADE" in sql
    assert "DEFAULT 'inactive'" in sql


def test_deployment_api_keys_store_only_a_fixed_length_digest_and_owner_bound_reference() -> None:
    key_table: Any = DeploymentAPIKey.__table__
    constraints = {
        constraint.name: constraint for constraint in key_table.constraints if constraint.name
    }

    assert constraints["ck_deployment_api_keys_digest_length"] is not None
    assert constraints["ck_deployment_api_keys_prefix"] is not None
    assert constraints["ck_deployment_api_keys_label_length"] is not None
    deployment_fk = constraints["fk_deployment_api_keys_deployment_owner"]
    assert deployment_fk.ondelete == "CASCADE"
    rotation_fk = constraints["fk_deployment_api_keys_rotated_from_same_deployment"]
    assert rotation_fk.ondelete == "CASCADE"
    assert {
        "uq_deployment_api_keys_identity",
        "uq_deployment_api_keys_prefix",
        "uq_deployment_api_keys_successor",
    } <= set(constraints)

    sql = str(CreateTable(key_table).compile(dialect=postgresql.dialect()))  # type: ignore[no-untyped-call]
    assert "key_digest BYTEA NOT NULL" in sql
    assert "ON DELETE CASCADE" in sql
    assert "rotated_from_id" in sql


def test_deployment_api_key_events_are_secret_free_and_cascade_with_the_key() -> None:
    event_table: Any = DeploymentAPIKeyEvent.__table__
    constraints = {
        constraint.name: constraint for constraint in event_table.constraints if constraint.name
    }

    assert constraints["ck_deployment_api_key_events_type"] is not None
    assert constraints["ck_deployment_api_key_events_rotation_target"] is not None
    assert constraints["fk_deployment_api_key_events_key_identity"].ondelete == "CASCADE"
    assert constraints["fk_deployment_api_key_events_related_key_identity"].ondelete == "CASCADE"
    columns = set(event_table.columns.keys())
    assert {"api_key_id", "related_api_key_id", "event_type", "created_at"} <= columns
    assert "key" not in columns
    assert "key_digest" not in columns

"""PostgreSQL schema contracts for owner-scoped model deployments."""

from __future__ import annotations

from typing import Any

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from mccarthy_api.deployments.models import Deployment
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

"""PostgreSQL schema contracts for owner-scoped models and immutable versions."""

from __future__ import annotations

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from mccarthy_api.accounts.models import User  # noqa: F401
from mccarthy_api.datasets.models import TrainingJob  # noqa: F401
from mccarthy_api.registry.models import Model, ModelVersion


def test_models_are_owner_scoped_with_case_insensitive_unique_names() -> None:
    table = Model.__table__
    owner_foreign_key = next(iter(table.c.owner_id.foreign_keys))

    assert owner_foreign_key.target_fullname == "users.id"
    assert owner_foreign_key.ondelete == "CASCADE"
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_models_name_length",
        "ck_models_description_length",
        "uq_models_id_owner",
    }
    assert {index.name for index in table.indexes} >= {
        "ix_models_owner_updated",
        "uq_models_owner_name_ci",
    }
    unique_name_index = next(
        index for index in table.indexes if index.name == "uq_models_owner_name_ci"
    )
    assert unique_name_index.unique is True
    assert "lower(name)" in str(
        CreateIndex(unique_name_index).compile(dialect=postgresql.dialect())
    )


def test_model_versions_enforce_owner_source_and_version_constraints() -> None:
    table = ModelVersion.__table__
    constraints = {
        constraint.name: constraint for constraint in table.constraints if constraint.name
    }

    assert constraints["fk_model_versions_model_owner"].ondelete == "CASCADE"
    assert constraints["fk_model_versions_source_run_owner"].ondelete == "RESTRICT"
    assert constraints["uq_model_versions_number"]
    assert constraints["uq_model_versions_source_run"]
    assert constraints["uq_model_versions_storage_key"]
    assert constraints["uq_model_versions_id_owner"]
    assert {
        "ck_model_versions_number_positive",
        "ck_model_versions_task_type",
        "ck_model_versions_matrix_format",
        "ck_model_versions_artifact_size_positive",
        "ck_model_versions_manifest_size_positive",
        "ck_model_versions_artifact_sha256",
    } <= set(constraints)
    assert table.c.algorithm_parameters.type.__class__.__name__ == "JSONB"
    assert table.c.experiment_config.type.__class__.__name__ == "JSONB"
    assert table.c.evaluation_snapshot.type.__class__.__name__ == "JSONB"
    assert table.c.manifest_metadata.type.__class__.__name__ == "JSONB"
    assert {index.name for index in table.indexes} >= {
        "ix_model_versions_model_history",
        "ix_model_versions_owner_created",
    }


def test_registry_tables_compile_for_postgresql_with_composite_owner_foreign_keys() -> None:
    model_sql = str(CreateTable(Model.__table__).compile(dialect=postgresql.dialect()))
    version_sql = str(CreateTable(ModelVersion.__table__).compile(dialect=postgresql.dialect()))
    training_sql = str(CreateTable(TrainingJob.__table__).compile(dialect=postgresql.dialect()))

    assert "ON DELETE CASCADE" in model_sql
    assert "FOREIGN KEY(model_id, owner_id)" in version_sql
    assert "FOREIGN KEY(source_training_job_id, owner_id)" in version_sql
    assert "ON DELETE RESTRICT" in version_sql
    assert "uq_training_jobs_id_owner" in training_sql

"""Dataset persistence schema contracts for P3-CP1."""

from __future__ import annotations

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from mccarthy_api.accounts.models import User  # noqa: F401
from mccarthy_api.datasets.models import (
    Dataset,
    DatasetVersion,
    IngestionJob,
    StorageDeletion,
    TrainingJob,
    TrainingJobLog,
)


def test_datasets_are_owned_by_users_and_have_bounded_names() -> None:
    table = Dataset.__table__
    owner_foreign_key = next(iter(table.c.owner_id.foreign_keys))

    assert owner_foreign_key.target_fullname == "users.id"
    assert owner_foreign_key.ondelete == "CASCADE"
    assert owner_foreign_key.constraint.name == "fk_datasets_owner_id_users"
    assert table.c.name.type.length == 255
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_datasets_name_length"
    }


def test_dataset_versions_are_ordered_immutable_file_records() -> None:
    table = DatasetVersion.__table__
    dataset_foreign_key = next(iter(table.c.dataset_id.foreign_keys))

    assert dataset_foreign_key.target_fullname == "datasets.id"
    assert dataset_foreign_key.ondelete == "CASCADE"
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_dataset_versions_number_positive",
        "ck_dataset_versions_original_filename",
        "ck_dataset_versions_source_format",
        "ck_dataset_versions_raw_size_positive",
        "ck_dataset_versions_raw_sha256",
        "ck_dataset_versions_status",
        "ck_dataset_versions_ready_complete",
        "ck_dataset_versions_parquet_size_positive",
        "uq_dataset_versions_number",
        "uq_dataset_versions_raw_storage_key",
        "uq_dataset_versions_parquet_storage_key",
    }
    assert table.c.profile.type.__class__.__name__ == "JSONB"
    assert table.c.raw_sha256.type.length == 64


def test_ingestion_jobs_have_one_durable_job_per_dataset_version() -> None:
    table = IngestionJob.__table__
    version_foreign_key = next(iter(table.c.dataset_version_id.foreign_keys))

    assert version_foreign_key.target_fullname == "dataset_versions.id"
    assert version_foreign_key.ondelete == "CASCADE"
    assert any(
        constraint.name == "uq_ingestion_jobs_dataset_version" for constraint in table.constraints
    )
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_ingestion_jobs_status",
        "ck_ingestion_jobs_attempt_count",
        "ck_ingestion_jobs_running_timestamps",
        "ck_ingestion_jobs_completed_timestamp",
    }


def test_storage_deletion_journal_survives_source_resource_deletion() -> None:
    table = StorageDeletion.__table__

    assert not table.c.source_id.foreign_keys
    assert any(
        constraint.name == "uq_storage_deletions_storage_key" for constraint in table.constraints
    )
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_storage_deletions_file_kind",
        "ck_storage_deletions_source_type",
        "ck_storage_deletions_storage_key",
        "ck_storage_deletions_status",
        "ck_storage_deletions_attempt_count",
        "ck_storage_deletions_done_timestamp",
    }


def test_training_jobs_are_owner_scoped_durable_queue_records() -> None:
    table = TrainingJob.__table__
    owner_foreign_key = next(iter(table.c.owner_id.foreign_keys))
    version_foreign_key = next(iter(table.c.dataset_version_id.foreign_keys))

    assert owner_foreign_key.target_fullname == "users.id"
    assert owner_foreign_key.ondelete == "CASCADE"
    assert version_foreign_key.target_fullname == "dataset_versions.id"
    assert version_foreign_key.ondelete == "CASCADE"
    assert table.c.algorithm_parameters.type.__class__.__name__ == "JSONB"
    assert table.c.experiment_config.type.__class__.__name__ == "JSONB"
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_training_jobs_status",
        "ck_training_jobs_attempt_count",
        "ck_training_jobs_memory_positive",
        "ck_training_jobs_task_type",
        "ck_training_jobs_matrix_format",
        "ck_training_jobs_train_rows_positive",
        "ck_training_jobs_feature_count_positive",
        "ck_training_jobs_running_timestamps",
        "ck_training_jobs_completed_timestamp",
        "ck_training_jobs_stage",
        "ck_training_jobs_artifact_metadata",
    }
    assert {index.name for index in table.indexes} >= {
        "ix_training_jobs_owner_queue",
        "ix_training_jobs_dispatch",
        "ix_training_jobs_running_heartbeat",
    }


def test_dataset_tables_compile_for_postgresql_with_lifecycle_constraints() -> None:
    dataset_sql = str(CreateTable(Dataset.__table__).compile(dialect=postgresql.dialect()))
    version_sql = str(CreateTable(DatasetVersion.__table__).compile(dialect=postgresql.dialect()))
    job_sql = str(CreateTable(IngestionJob.__table__).compile(dialect=postgresql.dialect()))
    deletion_sql = str(CreateTable(StorageDeletion.__table__).compile(dialect=postgresql.dialect()))
    training_sql = str(CreateTable(TrainingJob.__table__).compile(dialect=postgresql.dialect()))

    assert "ON DELETE CASCADE" in dataset_sql
    assert "raw_sha256 ~ '^[0-9a-f]{64}$'" in version_sql
    assert "status <> 'ready' OR" in version_sql
    assert "status <> 'running' OR" in job_sql
    assert "status <> 'done' OR" in deletion_sql
    assert "memory_estimate_bytes <= memory_budget_bytes" in training_sql
    assert "ON DELETE CASCADE" in training_sql


def test_training_job_logs_are_append_only_cursor_records() -> None:
    table = TrainingJobLog.__table__
    job_foreign_key = next(iter(table.c.job_id.foreign_keys))

    assert job_foreign_key.target_fullname == "training_jobs.id"
    assert job_foreign_key.ondelete == "CASCADE"
    assert table.c.id.primary_key
    assert table.c.id.type.__class__.__name__ == "BigInteger"
    assert table.c.created_at.nullable is False
    assert {constraint.name for constraint in table.constraints if constraint.name} >= {
        "ck_training_job_logs_message",
        "ck_training_job_logs_stage",
    }
    assert {index.name for index in table.indexes} >= {"ix_training_job_logs_job_cursor"}

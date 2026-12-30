"""Prove registry, deployment and API-key migrations round-trip without losing owner data.

This script is run only inside the uniquely named disposable Compose smoke project.
It seeds pre-registry records, downgrades the registry/deployment/API-key revisions, upgrades
to head again, and checks that the old records and latest schema are intact.
"""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from mccarthy_api.accounts.models import User
from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.models import Dataset, DatasetVersion, TrainingJob


def _migration_config() -> Config:
    repository_root = Path(__file__).resolve().parents[1]
    config = Config(str(repository_root / "backend" / "migrations" / "alembic.ini"))
    config.set_main_option("script_location", str(repository_root / "backend" / "migrations"))
    return config


def main() -> None:
    settings = get_settings()
    engine = create_database_engine(settings)
    owner_id = uuid4()
    dataset_id = uuid4()
    version_id = uuid4()
    training_job_id = uuid4()
    downgraded = False

    try:
        # These are legitimate pre-registry rows and deliberately have no storage files:
        # their purpose is to prove migration preservation, not to exercise ingestion.
        with Session(engine) as db:
            db.add(
                User(
                    id=owner_id,
                    email=f"migration-roundtrip-{owner_id.hex}@example.test",
                    display_name="Migration Roundtrip",
                    password_hash="migration-roundtrip-test-hash",
                )
            )
            db.add(Dataset(id=dataset_id, owner_id=owner_id, name="Migration roundtrip cohort"))
            db.add(
                DatasetVersion(
                    id=version_id,
                    dataset_id=dataset_id,
                    version_number=1,
                    original_filename="migration.csv",
                    source_format="csv",
                    raw_storage_key=f"raw/migration-roundtrip/{version_id}/source.csv",
                    raw_size_bytes=12,
                    raw_sha256="a" * 64,
                    status="queued",
                )
            )
            db.add(
                TrainingJob(
                    id=training_job_id,
                    owner_id=owner_id,
                    dataset_version_id=version_id,
                    status="queued",
                    stage="queued",
                    task_type="classification",
                    algorithm_id="logistic_regression",
                    algorithm_parameters={"C": 1.0},
                    experiment_config={"target_column": "target", "features": []},
                    matrix_format="dense",
                    memory_estimate_bytes=1,
                    memory_budget_bytes=1,
                    train_rows=1,
                    generated_feature_count=1,
                )
            )
            db.commit()

        config = _migration_config()
        command.downgrade(config, "0006_training_lifecycle")
        downgraded = True
        with engine.connect() as connection:
            tables = set(inspect(connection).get_table_names())
            assert "models" not in tables and "model_versions" not in tables
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
                "0006_training_lifecycle"
            )
            assert (
                connection.scalar(text("SELECT id FROM users WHERE id = :id"), {"id": owner_id})
                is not None
            )
            assert (
                connection.scalar(
                    text("SELECT id FROM datasets WHERE id = :id"), {"id": dataset_id}
                )
                is not None
            )
            assert (
                connection.scalar(
                    text("SELECT id FROM dataset_versions WHERE id = :id"), {"id": version_id}
                )
                is not None
            )
            assert (
                connection.scalar(
                    text("SELECT id FROM training_jobs WHERE id = :id"),
                    {"id": training_job_id},
                )
                is not None
            )
        print(
            "PASS: downgrade to 0006 removed registry/deployment schema and preserved owner data."
        )

        command.upgrade(config, "head")
        downgraded = False
        with engine.connect() as connection:
            inspector = inspect(connection)
            tables = set(inspector.get_table_names())
            assert {
                "models",
                "model_versions",
                "deployments",
                "deployment_api_keys",
                "deployment_api_key_events",
            }.issubset(tables)
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
                "0009_deployment_api_keys"
            )
            unique_constraints = {
                item["name"] for item in inspector.get_unique_constraints("training_jobs")
            }
            assert "uq_training_jobs_id_owner" in unique_constraints
            check_constraints = {
                item["name"] for item in inspector.get_check_constraints("model_versions")
            }
            assert "ck_model_versions_artifact_sha256" in check_constraints
            model_version_unique_constraints = {
                item["name"] for item in inspector.get_unique_constraints("model_versions")
            }
            assert "uq_model_versions_id_owner" in model_version_unique_constraints
            deployment_checks = {
                item["name"] for item in inspector.get_check_constraints("deployments")
            }
            assert {
                "ck_deployments_name_length",
                "ck_deployments_status",
            } <= deployment_checks
            deployment_foreign_keys = {
                item["name"]: item for item in inspector.get_foreign_keys("deployments")
            }
            deployment_version_fk = deployment_foreign_keys["fk_deployments_model_version_owner"]
            assert deployment_version_fk["constrained_columns"] == [
                "model_version_id",
                "owner_id",
            ]
            assert deployment_version_fk["referred_table"] == "model_versions"
            assert deployment_version_fk["referred_columns"] == ["id", "owner_id"]
            assert deployment_version_fk["options"]["ondelete"] == "CASCADE"

            api_key_checks = {
                item["name"] for item in inspector.get_check_constraints("deployment_api_keys")
            }
            assert {
                "ck_deployment_api_keys_prefix",
                "ck_deployment_api_keys_digest_length",
                "ck_deployment_api_keys_label_length",
                "ck_deployment_api_keys_expiry_after_creation",
                "ck_deployment_api_keys_revocation_after_creation",
                "ck_deployment_api_keys_not_self_rotated",
            } <= api_key_checks
            api_key_unique_constraints = {
                item["name"] for item in inspector.get_unique_constraints("deployment_api_keys")
            }
            assert {
                "uq_deployment_api_keys_identity",
                "uq_deployment_api_keys_prefix",
                "uq_deployment_api_keys_successor",
            } <= api_key_unique_constraints
            api_key_foreign_keys = {
                item["name"]: item for item in inspector.get_foreign_keys("deployment_api_keys")
            }
            assert (
                api_key_foreign_keys["fk_deployment_api_keys_deployment_owner"]["options"][
                    "ondelete"
                ]
                == "CASCADE"
            )
            assert (
                api_key_foreign_keys["fk_deployment_api_keys_rotated_from_same_deployment"][
                    "options"
                ]["ondelete"]
                == "CASCADE"
            )
            event_foreign_keys = {
                item["name"]: item
                for item in inspector.get_foreign_keys("deployment_api_key_events")
            }
            assert (
                event_foreign_keys["fk_deployment_api_key_events_key_identity"]["options"][
                    "ondelete"
                ]
                == "CASCADE"
            )
            assert (
                event_foreign_keys["fk_deployment_api_key_events_related_key_identity"]["options"][
                    "ondelete"
                ]
                == "CASCADE"
            )
            event_checks = {
                item["name"]
                for item in inspector.get_check_constraints("deployment_api_key_events")
            }
            assert {
                "ck_deployment_api_key_events_type",
                "ck_deployment_api_key_events_rotation_target",
            } <= event_checks
            trigger_exists = connection.scalar(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_trigger "
                    "WHERE tgname = 'trg_model_versions_immutable' AND NOT tgisinternal)"
                )
            )
            assert trigger_exists is True

        with Session(engine) as db:
            owner = db.get(User, owner_id)
            dataset = db.get(Dataset, dataset_id)
            version = db.get(DatasetVersion, version_id)
            training_job = db.get(TrainingJob, training_job_id)
            assert owner is not None
            assert dataset is not None and dataset.owner_id == owner_id
            assert version is not None and version.dataset_id == dataset_id
            assert training_job is not None and training_job.dataset_version_id == version_id
            db.delete(owner)
            db.commit()
        print(
            "PASS: upgrade to 0009 restored registry, deployment and API-key constraints "
            "and preserved owner data."
        )
    finally:
        if downgraded:
            # Leave the shared disposable integration database at head even after a failed
            # assertion, so Compose diagnostics and any follow-up test run see a valid schema.
            command.upgrade(_migration_config(), "head")
        with Session(engine) as db:
            owner = db.get(User, owner_id)
            if owner is not None:
                db.delete(owner)
                db.commit()
        engine.dispose()


if __name__ == "__main__":
    main()

"""Real PostgreSQL tests for the Phase 3 dataset persistence contract."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from mccarthy_api.core.database import create_database_engine
from mccarthy_api.core.settings import get_settings

pytestmark = pytest.mark.integration

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_CONFIG = REPOSITORY_ROOT / "backend" / "migrations" / "alembic.ini"


def test_dataset_constraints_and_deletion_journal_survive_owner_cascade() -> None:
    """Verify ownership, immutable version numbering, job state and journal durability."""
    engine = create_database_engine(get_settings())
    schema_name = f"p3data_{uuid4().hex}"
    user_id = uuid4()
    dataset_id = uuid4()
    version_id = uuid4()
    job_id = uuid4()
    deletion_id = uuid4()

    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema_name}"'))
            try:
                connection.execute(text(f'SET LOCAL search_path TO "{schema_name}"'))
                config = Config(str(ALEMBIC_CONFIG))
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
                command.check(config)

                connection.execute(
                    text(
                        "INSERT INTO users (id, email, display_name, password_hash) "
                        "VALUES (:id, :email, :name, :password_hash)"
                    ),
                    {
                        "id": user_id,
                        "email": f"{user_id.hex}@example.test",
                        "name": "Dataset Owner",
                        "password_hash": "test-hash",
                    },
                )
                connection.execute(
                    text("INSERT INTO datasets (id, owner_id, name) VALUES (:id, :owner, :name)"),
                    {"id": dataset_id, "owner": user_id, "name": "Sales data"},
                )

                version_values = {
                    "id": version_id,
                    "dataset_id": dataset_id,
                    "number": 1,
                    "filename": "sales.csv",
                    "format": "csv",
                    "raw_key": f"raw/{version_id.hex}",
                    "size": 128,
                    "sha256": "a" * 64,
                }
                insert_version = text(
                    "INSERT INTO dataset_versions "
                    "(id, dataset_id, version_number, original_filename, source_format, "
                    "raw_storage_key, raw_size_bytes, raw_sha256) "
                    "VALUES (:id, :dataset_id, :number, :filename, :format, :raw_key, :size, :sha256)"
                )
                connection.execute(insert_version, version_values)

                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(insert_version, {**version_values, "id": uuid4()})

                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        insert_version,
                        {
                            **version_values,
                            "id": uuid4(),
                            "number": 2,
                            "raw_key": f"raw/{uuid4().hex}",
                            "sha256": "not-a-sha256",
                        },
                    )

                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        insert_version,
                        {
                            **version_values,
                            "id": uuid4(),
                            "number": 2,
                            "raw_key": f"raw/{uuid4().hex}",
                            "format": "txt",
                        },
                    )

                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        text("UPDATE dataset_versions SET status = 'ready' WHERE id = :id"),
                        {"id": version_id},
                    )

                connection.execute(
                    text(
                        "UPDATE dataset_versions SET status = 'ready', "
                        "parquet_storage_key = :key, parquet_size_bytes = 256, "
                        "row_count = 10, column_count = 3, "
                        "profile = '{}'::jsonb, completed_at = now() WHERE id = :id"
                    ),
                    {"id": version_id, "key": f"parquet/{version_id.hex}"},
                )

                connection.execute(
                    text(
                        "INSERT INTO ingestion_jobs (id, dataset_version_id) "
                        "VALUES (:id, :version_id)"
                    ),
                    {"id": job_id, "version_id": version_id},
                )
                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        text("UPDATE ingestion_jobs SET status = 'running' WHERE id = :id"),
                        {"id": job_id},
                    )

                connection.execute(
                    text(
                        "UPDATE ingestion_jobs SET status = 'running', started_at = now(), "
                        "heartbeat_at = now() WHERE id = :id"
                    ),
                    {"id": job_id},
                )
                connection.execute(
                    text(
                        "UPDATE ingestion_jobs SET status = 'succeeded', completed_at = now() WHERE id = :id"
                    ),
                    {"id": job_id},
                )

                connection.execute(
                    text(
                        "INSERT INTO storage_deletions "
                        "(id, storage_key, file_kind, source_type, source_id) "
                        "VALUES (:id, :key, 'raw_upload', 'dataset_version', :source_id)"
                    ),
                    {
                        "id": deletion_id,
                        "key": f"raw/{version_id.hex}",
                        "source_id": version_id,
                    },
                )
                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        text("UPDATE storage_deletions SET status = 'done' WHERE id = :id"),
                        {"id": deletion_id},
                    )
                connection.execute(
                    text(
                        "UPDATE storage_deletions SET status = 'done', completed_at = now() WHERE id = :id"
                    ),
                    {"id": deletion_id},
                )

                connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
                assert connection.scalar(text("SELECT count(*) FROM datasets")) == 0
                assert connection.scalar(text("SELECT count(*) FROM dataset_versions")) == 0
                assert connection.scalar(text("SELECT count(*) FROM ingestion_jobs")) == 0
                assert connection.scalar(text("SELECT count(*) FROM storage_deletions")) == 1
            finally:
                connection.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
    finally:
        engine.dispose()

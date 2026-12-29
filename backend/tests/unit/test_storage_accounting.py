"""Shared quota accounting includes every current storage-bearing resource."""

from __future__ import annotations

from unittest.mock import Mock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from mccarthy_api.core.storage_accounting import owner_storage_usage_bytes


def test_owner_storage_usage_sums_datasets_training_artifacts_and_registry_copies() -> None:
    owner_id = uuid4()
    db = Mock()
    db.scalar.side_effect = [120, 340, 560]

    assert owner_storage_usage_bytes(db, owner_id) == 1020
    assert db.scalar.call_count == 3

    statements = [call.args[0] for call in db.scalar.call_args_list]
    compiled = [str(statement.compile(dialect=postgresql.dialect())) for statement in statements]
    assert "dataset_versions" in compiled[0]
    assert "training_jobs" in compiled[1]
    assert "model_versions" in compiled[2]

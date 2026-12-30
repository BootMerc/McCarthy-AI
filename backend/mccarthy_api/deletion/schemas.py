"""Shared response contracts for owner-visible confirmed deletion previews."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class DeletionFileKindImpact(BaseModel):
    kind: Literal["raw_upload", "parquet_snapshot", "model_artifact"]
    file_count: int
    total_bytes: int


class ResourceDeletionImpactResponse(BaseModel):
    resource_type: Literal["experiment", "model", "model_version"]
    resource: dict[str, object]
    dataset: dict[str, object] | None = None
    experiments: list[dict[str, object]]
    models: list[dict[str, object]]
    model_versions: list[dict[str, object]]
    files_by_kind: list[DeletionFileKindImpact]
    total_file_count: int
    total_bytes: int
    blockers: list[dict[str, object]]
    impact_token: str
    expires_at: datetime


class ResourceDeletionResponse(BaseModel):
    resource_id: UUID
    resource_type: Literal["experiment", "model", "model_version"]
    status: Literal["deletion_queued"]
    files_queued: int
    total_bytes: int
    message: str

"""Deployment request and response contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest
from pydantic import ValidationError

from mccarthy_api.deployments.models import Deployment
from mccarthy_api.deployments.router import DeploymentCreateRequest, _deployment_response
from mccarthy_api.registry.models import Model, ModelVersion


def test_deployment_create_request_normalizes_the_display_name() -> None:
    version_id = uuid4()

    request = DeploymentCreateRequest(
        model_version_id=version_id,
        name="  Customer Conversion Production  ",
    )

    assert request.model_version_id == version_id
    assert request.name == "Customer Conversion Production"


@pytest.mark.parametrize("name", ["", " ", "   "])
def test_deployment_create_request_rejects_empty_names(name: str) -> None:
    with pytest.raises(ValidationError):
        DeploymentCreateRequest(model_version_id=uuid4(), name=name)


def test_deployment_create_request_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        DeploymentCreateRequest.model_validate(
            {
                "model_version_id": uuid4(),
                "name": "Production",
                "owner_id": str(uuid4()),
            }
        )


def test_deployment_response_exposes_version_identity_but_no_storage_details() -> None:
    created_at = datetime(2026, 12, 30, tzinfo=UTC)
    owner_id = uuid4()
    version_id = uuid4()
    model_id = uuid4()
    deployment = cast(
        Deployment,
        SimpleNamespace(
            id=uuid4(),
            owner_id=owner_id,
            model_version_id=version_id,
            name="Production",
            status="inactive",
            created_at=created_at,
            updated_at=created_at,
            activated_at=None,
            deactivated_at=None,
        ),
    )
    model = cast(Model, SimpleNamespace(id=model_id, name="Customer Conversion Model"))
    version = cast(
        ModelVersion,
        SimpleNamespace(id=version_id, model_id=model_id, version_number=3),
    )

    result = _deployment_response(deployment, model, version).model_dump(mode="json")

    assert result["model_id"] == str(model_id)
    assert result["model_name"] == "Customer Conversion Model"
    assert result["model_version_id"] == str(version_id)
    assert result["model_version_number"] == 3
    assert result["status"] == "inactive"
    assert "artifact_storage_key" not in result
    assert "storage_root" not in result

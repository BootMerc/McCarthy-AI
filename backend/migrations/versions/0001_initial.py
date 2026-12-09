"""Initial schema baseline; product tables are added with their owning features.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish the migration baseline; no domain tables exist in CP2."""


def downgrade() -> None:
    """The baseline owns no domain objects to remove."""

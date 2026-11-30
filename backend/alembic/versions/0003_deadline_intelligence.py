"""Deadline intelligence preferences

Adds per-user deadline warning thresholds and dismissed-warning IDs.
All columns are nullable so existing rows are safe; code applies defaults.

Revision ID: 0003_deadline_intelligence
Revises: 0002_assignment_workspace
Create Date: 2026-11-28 01:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_deadline_intelligence"
down_revision: Union[str, Sequence[str], None] = "0002_assignment_workspace"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deadline_settings", sa.JSON(), nullable=True))
    op.add_column("users", sa.Column("dismissed_warnings", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "dismissed_warnings")
    op.drop_column("users", "deadline_settings")

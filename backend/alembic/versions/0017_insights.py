"""Dismissed suggestion tracking for contextual insights

Revision ID: 0017_insights
Revises: 0016_notes
Create Date: 2026-11-30 01:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0017_insights"
down_revision: Union[str, Sequence[str], None] = "0016_notes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("dismissed_suggestions", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "dismissed_suggestions")

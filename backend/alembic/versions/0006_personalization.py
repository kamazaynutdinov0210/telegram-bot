"""Personalization preferences

Adds a per-user JSON preferences column. Values are constrained by the
Pydantic schema in app/schemas/preferences.py — no arbitrary CSS is accepted.

Revision ID: 0006_personalization
Revises: 0005_focus_mode
Create Date: 2026-11-28 04:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_personalization"
down_revision: Union[str, Sequence[str], None] = "0005_focus_mode"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("ui_preferences", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "ui_preferences")

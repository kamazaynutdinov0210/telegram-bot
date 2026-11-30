"""Recurring schedule support

Materialized occurrences share a series_id; the master carries the rule.
Exceptions and occurrences are flagged so they can be edited independently.
All columns are nullable/defaulted, safe for existing rows.

Revision ID: 0004_recurring_schedules
Revises: 0003_deadline_intelligence
Create Date: 2026-11-28 02:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_recurring_schedules"
down_revision: Union[str, Sequence[str], None] = "0003_deadline_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("calendar_items", sa.Column("series_id", sa.Uuid(), nullable=True))
    op.create_index("ix_calendar_items_series_id", "calendar_items", ["series_id"])
    op.add_column("calendar_items", sa.Column("recurrence_rule", sa.String(length=255), nullable=True))
    op.add_column(
        "calendar_items",
        sa.Column("is_exception", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "calendar_items",
        sa.Column("is_occurrence", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("calendar_items", "is_occurrence")
    op.drop_column("calendar_items", "is_exception")
    op.drop_column("calendar_items", "recurrence_rule")
    op.drop_index("ix_calendar_items_series_id", table_name="calendar_items")
    op.drop_column("calendar_items", "series_id")

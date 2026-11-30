"""Onboarding and personal availability

Adds first-run onboarding state, planning mode, working hours and notification
preferences. Sample items are explicitly flagged so they can be removed.

Revision ID: 0007_onboarding_availability
Revises: 0006_personalization
Create Date: 2026-11-29 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_onboarding_availability"
down_revision: Union[str, Sequence[str], None] = "0006_personalization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("onboarding_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("users", sa.Column("language", sa.String(length=16), nullable=False, server_default="en"))
    op.add_column("users", sa.Column("planning_mode", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("working_hours_start", sa.String(length=5), nullable=False, server_default="09:00"))
    op.add_column("users", sa.Column("working_hours_end", sa.String(length=5), nullable=False, server_default="18:00"))
    op.add_column("users", sa.Column("buffer_minutes", sa.Integer(), nullable=False, server_default="15"))
    op.add_column("users", sa.Column("notification_prefs", sa.JSON(), nullable=True))
    op.add_column("users", sa.Column("dashboard_config", sa.JSON(), nullable=True))
    op.add_column(
        "calendar_items",
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("calendar_items", "is_sample")
    op.drop_column("users", "dashboard_config")
    op.drop_column("users", "notification_prefs")
    op.drop_column("users", "buffer_minutes")
    op.drop_column("users", "working_hours_end")
    op.drop_column("users", "working_hours_start")
    op.drop_column("users", "planning_mode")
    op.drop_column("users", "language")
    op.drop_column("users", "onboarding_completed")

"""Focus mode sessions

Adds optional focus sessions linked to an owned calendar item, plus per-user
focus preferences. No activity data beyond timestamps is collected.

Revision ID: 0005_focus_mode
Revises: 0004_recurring_schedules
Create Date: 2026-11-28 03:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_focus_mode"
down_revision: Union[str, Sequence[str], None] = "0004_recurring_schedules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("focus_settings", sa.JSON(), nullable=True))

    op.create_table(
        "focus_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "item_id",
            sa.Uuid(),
            sa.ForeignKey("calendar_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("planned_minutes", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("break_minutes", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accumulated_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_focus_sessions_user_status", "focus_sessions", ["user_id", "status"])
    op.create_index("ix_focus_sessions_user_started", "focus_sessions", ["user_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_focus_sessions_user_started", table_name="focus_sessions")
    op.drop_index("ix_focus_sessions_user_status", table_name="focus_sessions")
    op.drop_table("focus_sessions")
    op.drop_column("users", "focus_settings")

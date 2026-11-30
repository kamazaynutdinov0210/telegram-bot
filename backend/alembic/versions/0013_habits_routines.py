"""Habits and routines (independent of calendar items)

Revision ID: 0013_habits_routines
Revises: 0012_exam_prep
Create Date: 2026-11-29 06:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013_habits_routines"
down_revision: Union[str, Sequence[str], None] = "0012_exam_prep"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "habits",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("frequency_type", sa.String(length=16), nullable=False, server_default="daily"),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("target_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reminder_times", sa.JSON(), nullable=True),
        sa.Column("color", sa.String(length=32), nullable=False, server_default="indigo"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("vacation_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_habits_user_status", "habits", ["user_id", "status"])

    op.create_table(
        "habit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("habit_id", sa.Uuid(), sa.ForeignKey("habits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("log_date", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_habit_logs_user_habit_date", "habit_logs", ["user_id", "habit_id", "log_date"], unique=True
    )

    op.create_table(
        "routines",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_routines_user_name", "routines", ["user_id", "name"])


def downgrade() -> None:
    op.drop_index("ix_routines_user_name", table_name="routines")
    op.drop_table("routines")
    op.drop_index("ix_habit_logs_user_habit_date", table_name="habit_logs")
    op.drop_table("habit_logs")
    op.drop_index("ix_habits_user_status", table_name="habits")
    op.drop_table("habits")

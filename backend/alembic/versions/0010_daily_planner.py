"""Daily plans and time blocks

Deterministic time blocking. Plans are explicit records; suggestions are not
persisted until the user confirms them.

Revision ID: 0010_daily_planner
Revises: 0009_backups
Create Date: 2026-11-29 03:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_daily_planner"
down_revision: Union[str, Sequence[str], None] = "0009_backups"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "daily_plans",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_daily_plans_user_date", "daily_plans", ["user_id", "plan_date"], unique=True)

    op.create_table(
        "time_blocks",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan_id", sa.Uuid(), sa.ForeignKey("daily_plans.id", ondelete="CASCADE"), nullable=True),
        sa.Column("item_id", sa.Uuid(), sa.ForeignKey("calendar_items.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_time_blocks_user_start", "time_blocks", ["user_id", "start_at"])


def downgrade() -> None:
    op.drop_index("ix_time_blocks_user_start", table_name="time_blocks")
    op.drop_table("time_blocks")
    op.drop_index("ix_daily_plans_user_date", table_name="daily_plans")
    op.drop_table("daily_plans")

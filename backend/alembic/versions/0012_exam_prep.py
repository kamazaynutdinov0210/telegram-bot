"""Exam preparation plans

Adds approved plans linked to an owned exam item. Study steps reuse CalendarItem
via exam_plan_id instead of creating a parallel task system.

Revision ID: 0012_exam_prep
Revises: 0011_academic_core
Create Date: 2026-11-29 05:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012_exam_prep"
down_revision: Union[str, Sequence[str], None] = "0011_academic_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exam_plans",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exam_item_id", sa.Uuid(), sa.ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_exam_plans_user_exam", "exam_plans", ["user_id", "exam_item_id"], unique=True)
    op.add_column(
        "calendar_items",
        sa.Column("exam_plan_id", sa.Uuid(), sa.ForeignKey("exam_plans.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("calendar_items", "exam_plan_id")
    op.drop_index("ix_exam_plans_user_exam", table_name="exam_plans")
    op.drop_table("exam_plans")

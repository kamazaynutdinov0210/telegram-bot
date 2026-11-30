"""Academic core: semesters, courses, grades, relationships

Additive and safe for existing data. CalendarItem gains optional academic links
and grade fields; no existing assignment records are modified.

Revision ID: 0011_academic_core
Revises: 0010_daily_planner
Create Date: 2026-11-29 04:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_academic_core"
down_revision: Union[str, Sequence[str], None] = "0010_daily_planner"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "semesters",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_semesters_user_dates", "semesters", ["user_id", "start_date"])

    op.create_table(
        "courses",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("semester_id", sa.Uuid(), sa.ForeignKey("semesters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=True),
        sa.Column("instructor", sa.String(length=120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("color", sa.String(length=32), nullable=False, server_default="indigo"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("grade_config", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_courses_user_name", "courses", ["user_id", "name"])
    op.create_index("ix_courses_semester_id", "courses", ["semester_id"])

    op.add_column("calendar_items", sa.Column("course_id", sa.Uuid(), sa.ForeignKey("courses.id", ondelete="SET NULL"), nullable=True))
    op.add_column("calendar_items", sa.Column("grade", sa.Numeric(8, 2), nullable=True))
    op.add_column("calendar_items", sa.Column("max_grade", sa.Numeric(8, 2), nullable=True))
    op.add_column("calendar_items", sa.Column("grade_weight", sa.Numeric(6, 2), nullable=True))
    op.add_column("calendar_items", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("calendar_items", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_calendar_items_course_id", "calendar_items", ["course_id"])


def downgrade() -> None:
    op.drop_index("ix_calendar_items_course_id", table_name="calendar_items")
    op.drop_column("calendar_items", "completed_at")
    op.drop_column("calendar_items", "submitted_at")
    op.drop_column("calendar_items", "grade_weight")
    op.drop_column("calendar_items", "max_grade")
    op.drop_column("calendar_items", "grade")
    op.drop_column("calendar_items", "course_id")
    op.drop_index("ix_courses_semester_id", table_name="courses")
    op.drop_index("ix_courses_user_name", table_name="courses")
    op.drop_table("courses")
    op.drop_index("ix_semesters_user_dates", table_name="semesters")
    op.drop_table("semesters")

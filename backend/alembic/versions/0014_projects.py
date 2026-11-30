"""Projects, milestones and task dependencies

Revision ID: 0014_projects
Revises: 0013_habits_routines
Create Date: 2026-11-29 07:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014_projects"
down_revision: Union[str, Sequence[str], None] = "0013_habits_routines"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("color", sa.String(length=32), nullable=False, server_default="indigo"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_projects_user_status", "projects", ["user_id", "status"])

    op.create_table(
        "project_milestones",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_project_milestones_project", "project_milestones", ["project_id"])

    op.create_table(
        "task_dependencies",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id", sa.Uuid(), sa.ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("depends_on_id", sa.Uuid(), sa.ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_task_dependencies_task", "task_dependencies", ["user_id", "task_id"], unique=True)

    op.add_column(
        "calendar_items",
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_calendar_items_project_id", "calendar_items", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_calendar_items_project_id", table_name="calendar_items")
    op.drop_column("calendar_items", "project_id")
    op.drop_index("ix_task_dependencies_task", table_name="task_dependencies")
    op.drop_table("task_dependencies")
    op.drop_index("ix_project_milestones_project", table_name="project_milestones")
    op.drop_table("project_milestones")
    op.drop_index("ix_projects_user_status", table_name="projects")
    op.drop_table("projects")

"""Weekly review records

Revision ID: 0015_weekly_reviews
Revises: 0014_projects
Create Date: 2026-11-29 08:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015_weekly_reviews"
down_revision: Union[str, Sequence[str], None] = "0014_projects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "weekly_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("priorities", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_weekly_reviews_user_week", "weekly_reviews", ["user_id", "week_start"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_weekly_reviews_user_week", table_name="weekly_reviews")
    op.drop_table("weekly_reviews")

"""Global search indexes and search history

Adds user-side search history plus indexes used by the DB-side global search.
Forward-only; existing data is untouched.

Revision ID: 0008_search_indexes
Revises: 0007_onboarding_availability
Create Date: 2026-11-29 01:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_search_indexes"
down_revision: Union[str, Sequence[str], None] = "0007_onboarding_availability"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("search_history", sa.JSON(), nullable=True))
    op.create_index("ix_calendar_items_user_title", "calendar_items", ["user_id", "title"])
    op.create_index("ix_attachments_user_display_name", "attachments", ["user_id", "display_name"])


def downgrade() -> None:
    op.drop_index("ix_attachments_user_display_name", table_name="attachments")
    op.drop_index("ix_calendar_items_user_title", table_name="calendar_items")
    op.drop_column("users", "search_history")

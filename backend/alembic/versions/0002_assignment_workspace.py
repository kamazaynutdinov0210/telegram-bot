"""Assignment workspace fields

Adds optional workspace metadata to calendar_items and a purpose label to
attachments. All columns are nullable/defaulted so existing user data is safe.

Revision ID: 0002_assignment_workspace
Revises: 0001_initial_schema
Create Date: 2026-11-28 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_assignment_workspace"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "calendar_items",
        sa.Column("release_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "calendar_items",
        sa.Column("submission_link", sa.String(length=1024), nullable=True),
    )
    op.add_column(
        "calendar_items",
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "calendar_items",
        sa.Column("checklist", sa.JSON(), nullable=True),
    )
    op.add_column(
        "attachments",
        sa.Column(
            "purpose",
            sa.String(length=32),
            nullable=False,
            server_default="reference",
        ),
    )


def downgrade() -> None:
    op.drop_column("attachments", "purpose")
    op.drop_column("calendar_items", "checklist")
    op.drop_column("calendar_items", "notes")
    op.drop_column("calendar_items", "submission_link")
    op.drop_column("calendar_items", "release_at")

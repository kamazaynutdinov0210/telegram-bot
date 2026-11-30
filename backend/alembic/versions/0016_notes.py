"""Personal knowledge vault: notes, tags, folders and links

Revision ID: 0016_notes
Revises: 0015_weekly_reviews
Create Date: 2026-11-30 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016_notes"
down_revision: Union[str, Sequence[str], None] = "0015_weekly_reviews"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notes",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("folder", sa.String(length=120), nullable=True),
        sa.Column("favorite", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notes_user_updated", "notes", ["user_id", "updated_at"])
    op.create_index("ix_notes_user_folder", "notes", ["user_id", "folder"])

    op.create_table(
        "note_links",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note_id", sa.Uuid(), sa.ForeignKey("notes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_type", sa.String(length=32), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_note_links_note", "note_links", ["user_id", "note_id"])
    op.create_index("ix_note_links_target", "note_links", ["user_id", "target_type", "target_id"])


def downgrade() -> None:
    op.drop_index("ix_note_links_target", table_name="note_links")
    op.drop_index("ix_note_links_note", table_name="note_links")
    op.drop_table("note_links")
    op.drop_index("ix_notes_user_folder", table_name="notes")
    op.drop_index("ix_notes_user_updated", table_name="notes")
    op.drop_table("notes")

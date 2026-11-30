"""Attachment folders and configurable storage quotas

Forward-only additive migration: existing attachment security behaviour is
unchanged. Deleting a folder sets attachment.folder_id to NULL at the DB level,
while the API additionally refuses to delete non-empty folders.

Revision ID: 0019_folders_and_storage_quota
Revises: 0018_collaboration
Create Date: 2026-11-30 03:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019_folders_and_storage_quota"
down_revision: Union[str, Sequence[str], None] = "0018_collaboration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "folders",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "parent_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("folders.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_folders_user_id", "folders", ["user_id"])
    op.create_index("ix_folders_user_parent", "folders", ["user_id", "parent_id"])

    # NULL means use the global STORAGE_QUOTA_MB application setting.
    op.add_column("users", sa.Column("storage_quota_bytes", sa.BigInteger(), nullable=True))

    op.add_column(
        "attachments",
        sa.Column(
            "folder_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("folders.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_attachments_folder_id", "attachments", ["folder_id"])


def downgrade() -> None:
    op.drop_index("ix_attachments_folder_id", table_name="attachments")
    op.drop_column("attachments", "folder_id")
    op.drop_column("users", "storage_quota_bytes")
    op.drop_index("ix_folders_user_parent", table_name="folders")
    op.drop_index("ix_folders_user_id", table_name="folders")
    op.drop_table("folders")

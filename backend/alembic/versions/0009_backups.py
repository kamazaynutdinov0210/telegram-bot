"""Backup records

Stores metadata for generated user data archives. Files live in the existing
private storage with opaque keys; nothing is publicly accessible.

Revision ID: 0009_backups
Revises: 0008_search_indexes
Create Date: 2026-11-29 02:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_backups"
down_revision: Union[str, Sequence[str], None] = "0008_search_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "backups",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_backups_user_created", "backups", ["user_id", "created_at"])
    op.create_index("ix_backups_storage_key", "backups", ["storage_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_backups_storage_key", table_name="backups")
    op.drop_index("ix_backups_user_created", table_name="backups")
    op.drop_table("backups")

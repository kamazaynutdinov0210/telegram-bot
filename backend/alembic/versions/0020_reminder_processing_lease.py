"""Reminder processing lease for stale-claim recovery.

Adds an explicit timestamp that records when a worker claimed a reminder row,
so a subsequent recovery pass can distinguish abandoned claims from claims that
are still being processed by another worker.

Revision ID: 0020_reminder_processing_lease
Revises: 0019_folders_and_storage_quota
Create Date: 2026-12-05 00:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_reminder_processing_lease"
down_revision: Union[str, Sequence[str], None] = "0019_folders_and_storage_quota"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "reminders",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_reminders_status_processing_started",
        "reminders",
        ["status", "processing_started_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_reminders_status_processing_started", table_name="reminders")
    op.drop_column("reminders", "processing_started_at")

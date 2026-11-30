"""Notification center schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.reminder import ReminderStatus


class NotificationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_id: UUID
    item_title: str
    remind_at: datetime
    status: ReminderStatus
    retry_count: int
    next_retry_at: datetime | None = None
    last_error: str | None = None
    sent_at: datetime | None = None


class NotificationList(BaseModel):
    total: int
    items: list[NotificationItem]

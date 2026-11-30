"""Notification center business logic (read-only history + safe actions)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.reminder import ReminderStatus
from app.models.user import User
from app.repositories.reminder_repo import ReminderRepository
from app.schemas.notification import NotificationItem, NotificationList


class NotificationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ReminderRepository(db)

    async def list_notifications(
        self,
        user: User,
        status_filter: ReminderStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> NotificationList:
        rows = await self.repo.list_for_user(
            user.id, status=status_filter, limit=limit, offset=offset
        )
        total = await self.repo.count_for_user(user.id, status_filter)
        return NotificationList(
            total=total,
            items=[
                NotificationItem(
                    id=r.id,
                    item_id=r.item_id,
                    item_title=title,
                    remind_at=r.remind_at,
                    status=r.status,
                    retry_count=r.retry_count,
                    next_retry_at=r.next_retry_at,
                    last_error=r.last_error,
                    sent_at=r.sent_at,
                )
                for r, title in rows
            ],
        )

    async def cancel(self, user: User, reminder_id: UUID) -> NotificationItem:
        reminder = await self.repo.get_owned(user.id, reminder_id)
        if reminder is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
        reminder.status = ReminderStatus.CANCELLED
        await self.db.commit()
        return await self._item(user, reminder)

    async def snooze(
        self,
        user: User,
        reminder_id: UUID,
        minutes: int = 10,
    ) -> NotificationItem:
        reminder = await self.repo.get_owned(user.id, reminder_id)
        if reminder is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reminder not found.")
        if reminder.status not in (ReminderStatus.PENDING, ReminderStatus.FAILED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only pending or failed reminders can be snoozed.",
            )
        reminder.status = ReminderStatus.PENDING
        reminder.remind_at = datetime.now(UTC) + timedelta(minutes=minutes)
        reminder.next_retry_at = None
        reminder.idempotency_key = f"rem-{reminder.item_id}-{uuid4().hex}"
        await self.db.commit()
        return await self._item(user, reminder)

    async def _item(self, user: User, reminder) -> NotificationItem:
        from sqlalchemy import select

        from app.models.calendar_item import CalendarItem

        title = (
            await self.db.execute(
                select(CalendarItem.title).where(CalendarItem.id == reminder.item_id)
            )
        ).scalar_one_or_none() or "Item"
        return NotificationItem(
            id=reminder.id,
            item_id=reminder.item_id,
            item_title=title,
            remind_at=reminder.remind_at,
            status=reminder.status,
            retry_count=reminder.retry_count,
            next_retry_at=reminder.next_retry_at,
            last_error=reminder.last_error,
            sent_at=reminder.sent_at,
        )


__all__ = ["NotificationService"]

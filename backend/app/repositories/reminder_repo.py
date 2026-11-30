"""Ownership-scoped reminder data access."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem
from app.models.reminder import Reminder, ReminderStatus


class ReminderRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[tuple[Reminder, str]]:
        stmt = (
            select(Reminder, CalendarItem.title)
            .join(CalendarItem, CalendarItem.id == Reminder.item_id)
            .where(Reminder.user_id == user_id)
        )
        if status:
            stmt = stmt.where(Reminder.status == status)
        stmt = stmt.order_by(Reminder.remind_at.desc()).limit(limit).offset(offset)
        rows = (await self.db.execute(stmt)).all()
        return [(row[0], row[1]) for row in rows]

    async def count_for_user(
        self,
        user_id: UUID,
        status: ReminderStatus | None = None,
    ) -> int:
        stmt = select(func.count(Reminder.id)).where(Reminder.user_id == user_id)
        if status:
            stmt = stmt.where(Reminder.status == status)
        return int((await self.db.scalar(stmt)) or 0)

    async def get_owned(self, user_id: UUID, reminder_id: UUID) -> Reminder | None:
        result = await self.db.execute(
            select(Reminder).where(
                Reminder.id == reminder_id,
                Reminder.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

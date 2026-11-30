from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.calendar_item import CalendarItem, ItemPriority, ItemStatus, ItemType


class CalendarItemRepository:
    """Data-access layer for CalendarItem records with strict ownership filtering."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, item: CalendarItem) -> CalendarItem:
        self.db.add(item)
        await self.db.flush()
        return item

    async def get_owned(self, user_id: UUID, item_id: UUID) -> CalendarItem | None:
        stmt = (
            select(CalendarItem)
            .options(selectinload(CalendarItem.attachments))
            .where(CalendarItem.id == item_id, CalendarItem.user_id == user_id)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_items(
        self,
        user_id: UUID,
        *,
        item_type: ItemType | None = None,
        status: ItemStatus | None = None,
        priority: ItemPriority | None = None,
        course_name: str | None = None,
        search: str | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[CalendarItem]:
        stmt = (
            select(CalendarItem)
            .options(selectinload(CalendarItem.attachments))
            .where(CalendarItem.user_id == user_id)
        )

        if item_type is not None:
            stmt = stmt.where(CalendarItem.item_type == item_type)
        if status is not None:
            stmt = stmt.where(CalendarItem.status == status)
        if priority is not None:
            stmt = stmt.where(CalendarItem.priority == priority)
        if course_name:
            stmt = stmt.where(CalendarItem.course_name.ilike(f"%{course_name.strip()}%"))
        if search:
            q = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    CalendarItem.title.ilike(q),
                    CalendarItem.description.ilike(q),
                    CalendarItem.course_name.ilike(q),
                )
            )
        if from_dt is not None and to_dt is not None:
            stmt = stmt.where(self._window_overlap_filter(from_dt, to_dt))

        stmt = stmt.order_by(
            CalendarItem.start_at.asc().nulls_last(),
            CalendarItem.due_at.asc().nulls_last(),
            CalendarItem.created_at.asc(),
        ).limit(limit).offset(offset)

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_for_date_window(
        self,
        user_id: UUID,
        day_start_utc: datetime,
        day_end_utc: datetime,
    ) -> list[CalendarItem]:
        """Return all owned items scheduled or due within [day_start_utc, day_end_utc)."""
        stmt = (
            select(CalendarItem)
            .options(selectinload(CalendarItem.attachments))
            .where(
                CalendarItem.user_id == user_id,
                self._window_overlap_filter(day_start_utc, day_end_utc),
            )
            .order_by(
                CalendarItem.all_day.desc(),
                CalendarItem.start_at.asc().nulls_last(),
                CalendarItem.due_at.asc().nulls_last(),
                CalendarItem.created_at.asc(),
            )
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    def _window_overlap_filter(window_start: datetime, window_end: datetime):
        return or_(
            # Due date falls in [window_start, window_end)
            and_(
                CalendarItem.due_at.is_not(None),
                CalendarItem.due_at >= window_start,
                CalendarItem.due_at < window_end,
            ),
            # Event with start and end overlaps [window_start, window_end)
            and_(
                CalendarItem.start_at.is_not(None),
                CalendarItem.end_at.is_not(None),
                CalendarItem.start_at < window_end,
                CalendarItem.end_at > window_start,
            ),
            # Point-in-time start_at without end_at falls in [window_start, window_end)
            and_(
                CalendarItem.start_at.is_not(None),
                CalendarItem.end_at.is_(None),
                CalendarItem.start_at >= window_start,
                CalendarItem.start_at < window_end,
            ),
        )

    async def list_series(self, user_id: UUID, series_id: UUID) -> list[CalendarItem]:
        stmt = (
            select(CalendarItem)
            .options(selectinload(CalendarItem.attachments))
            .where(
                CalendarItem.user_id == user_id,
                CalendarItem.series_id == series_id,
            )
            .order_by(
                CalendarItem.start_at.asc().nulls_last(),
                CalendarItem.due_at.asc().nulls_last(),
            )
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def delete(self, item: CalendarItem) -> None:
        await self.db.delete(item)
        await self.db.flush()

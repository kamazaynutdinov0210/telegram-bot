"""Database-side global search across items and attachments.

All queries are ownership-scoped and paginated; the full dataset is never sent
to the frontend.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attachment import Attachment
from app.models.calendar_item import CalendarItem, ItemPriority, ItemStatus
from app.models.user import User
from app.schemas.search import SearchResponse, SearchResult


class SearchService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def search(
        self,
        user: User,
        query: str,
        *,
        entity: str = "all",
        status_filter: ItemStatus | None = None,
        priority: ItemPriority | None = None,
        course_name: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> SearchResponse:
        query = query.strip()
        if len(query) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Search query must be at least 2 characters.",
            )
        pattern = f"%{query}%"
        results: list[SearchResult] = []
        total = 0

        if entity in ("all", "item"):
            conditions = [
                CalendarItem.user_id == user.id,
                or_(
                    CalendarItem.title.ilike(pattern),
                    CalendarItem.description.ilike(pattern),
                    CalendarItem.course_name.ilike(pattern),
                    CalendarItem.location.ilike(pattern),
                    CalendarItem.notes.ilike(pattern),
                ),
            ]
            if status_filter:
                conditions.append(CalendarItem.status == status_filter)
            if priority:
                conditions.append(CalendarItem.priority == priority)
            if course_name:
                conditions.append(CalendarItem.course_name.ilike(f"%{course_name}%"))
            if from_date:
                conditions.append(CalendarItem.start_at >= from_date)
            if to_date:
                conditions.append(CalendarItem.start_at <= to_date)

            count = await self.db.scalar(
                select(func.count(CalendarItem.id)).where(*conditions)
            )
            total += int(count or 0)
            rows = (
                await self.db.execute(
                    select(CalendarItem)
                    .where(*conditions)
                    .order_by(CalendarItem.updated_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            for item in rows:
                results.append(
                    SearchResult(
                        entity="item",
                        id=item.id,
                        title=item.title,
                        snippet=(item.description or item.notes or "")[:180] or None,
                        date=item.start_at or item.due_at,
                        type=item.item_type.value,
                        status=item.status.value,
                    )
                )

        if entity in ("all", "attachment"):
            conditions = [
                Attachment.user_id == user.id,
                Attachment.is_deleted.is_(False),
                or_(
                    Attachment.display_name.ilike(pattern),
                    Attachment.original_filename.ilike(pattern),
                ),
            ]
            count = await self.db.scalar(
                select(func.count(Attachment.id)).where(*conditions)
            )
            total += int(count or 0)
            rows = (
                await self.db.execute(
                    select(Attachment)
                    .where(*conditions)
                    .order_by(Attachment.updated_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            ).scalars().all()
            for att in rows:
                results.append(
                    SearchResult(
                        entity="attachment",
                        id=att.id,
                        title=att.display_name,
                        snippet=None,
                        date=att.created_at,
                        item_id=att.item_id,
                        type=att.file_extension,
                    )
                )

        def _sort_key(result: SearchResult) -> datetime:
            when = result.date
            if when is None:
                return datetime.min.replace(tzinfo=UTC)
            return when if when.tzinfo else when.replace(tzinfo=UTC)

        results.sort(key=_sort_key, reverse=True)

        history = list(user.search_history or [])
        if query.lower() not in [h.lower() for h in history]:
            history.insert(0, query)
        user.search_history = history[:20]
        await self.db.commit()

        return SearchResponse(query=query, total=total, results=results, history=history[:20])


__all__ = ["SearchService"]

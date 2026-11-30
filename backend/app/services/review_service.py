"""Weekly review generated from real user data (never invented)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus
from app.models.focus_session import FocusSession
from app.models.habit import HabitLog
from app.models.review import WeeklyReview
from app.models.user import User
from app.schemas.review import ReviewItem, ReviewPreview, ReviewResponse, ReviewSaveRequest


class ReviewService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _monday(target: date) -> date:
        return target - timedelta(days=target.weekday())

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    async def preview(self, user: User, week_start: date) -> ReviewPreview:
        week_start = self._monday(week_start)
        week_end = week_start + timedelta(days=6)
        now = datetime.now(UTC)
        rows = list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user.id,
                        CalendarItem.due_at.is_not(None),
                    )
                )
            ).scalars().all()
        )

        completed = [
            item for item in rows
            if item.status == ItemStatus.COMPLETED
            and (due := self._as_utc(item.due_at)) and week_start <= due.date() <= week_end
        ]
        overdue = [
            item for item in rows
            if item.status in (ItemStatus.PENDING, ItemStatus.IN_PROGRESS)
            and (due := self._as_utc(item.due_at)) and due < now
        ]
        upcoming = [
            item for item in rows
            if item.status in (ItemStatus.PENDING, ItemStatus.IN_PROGRESS)
            and (due := self._as_utc(item.due_at))
            and week_end < due.date() <= (now + timedelta(days=14)).date()
        ]
        unfinished = [
            item for item in rows
            if item.status == ItemStatus.IN_PROGRESS
            and (due := self._as_utc(item.due_at)) and due.date() <= week_end
        ]

        workload: dict[str, int] = {}
        for item in rows:
            if (due := self._as_utc(item.due_at)) and week_start <= due.date() <= week_end:
                key = due.date().isoformat()
                workload[key] = workload.get(key, 0) + 1

        focus = list(
            (
                await self.db.execute(
                    select(FocusSession).where(
                        FocusSession.user_id == user.id,
                        FocusSession.started_at >= week_start,
                        FocusSession.started_at <= week_end + timedelta(days=1),
                    )
                )
            ).scalars().all()
        )
        focus_minutes = sum(s.accumulated_seconds or 0 for s in focus) // 60

        try:
            tz = ZoneInfo(user.timezone or "UTC")
        except ZoneInfoNotFoundError:
            tz = ZoneInfo("UTC")
        local_start = datetime.combine(week_start, datetime.min.time(), tzinfo=tz)
        local_end = datetime.combine(week_end, datetime.min.time(), tzinfo=tz) + timedelta(days=1)
        habit_count = await self.db.scalar(
            select(func.count(HabitLog.id)).where(
                HabitLog.user_id == user.id,
                HabitLog.log_date >= local_start.date(),
                HabitLog.log_date <= local_end.date(),
                HabitLog.count > 0,
            )
        )

        def brief(items: list[CalendarItem]) -> list[ReviewItem]:
            return [
                ReviewItem(
                    id=item.id,
                    title=item.title,
                    date=self._as_utc(item.due_at),
                )
                for item in items[:10]
            ]

        return ReviewPreview(
            week_start=week_start,
            week_end=week_end,
            completed_count=len(completed),
            overdue=brief(overdue),
            upcoming=brief(upcoming),
            unfinished_priorities=brief(unfinished),
            focus_minutes=focus_minutes,
            habit_completions=int(habit_count or 0),
            workload_by_day=workload,
        )

    async def save(self, user: User, payload: ReviewSaveRequest) -> ReviewResponse:
        week_start = self._monday(payload.week_start)
        review = (
            await self.db.execute(
                select(WeeklyReview).where(
                    WeeklyReview.user_id == user.id,
                    WeeklyReview.week_start == week_start,
                )
            )
        ).scalar_one_or_none()
        if review is None:
            review = WeeklyReview(user_id=user.id, week_start=week_start)
            self.db.add(review)
        review.notes = payload.notes
        review.priorities = payload.priorities[:20]
        await self.db.commit()
        await self.db.refresh(review)
        return ReviewResponse.model_validate(review)

    async def list_reviews(self, user: User) -> list[ReviewResponse]:
        rows = (
            await self.db.execute(
                select(WeeklyReview)
                .where(WeeklyReview.user_id == user.id)
                .order_by(WeeklyReview.week_start.desc())
            )
        ).scalars().all()
        return [ReviewResponse.model_validate(r) for r in rows]


__all__ = ["ReviewService"]

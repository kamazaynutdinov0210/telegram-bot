"""Deterministic daily scheduling engine.

Produces explainable time-block suggestions from working hours, fixed events,
existing blocks, task durations, priorities and deadlines. Nothing is persisted
until the user explicitly applies a suggestion or creates a block.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import CalendarItem, ItemPriority
from app.models.planner import BlockSource, DailyPlan, TimeBlock
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.planner import (
    BlockCreate,
    PlanResponse,
    PlanSuggestion,
    SuggestedBlock,
    SuggestionRequest,
    TimeBlockResponse,
    UnscheduledItem,
    WorkloadSummary,
)

PRIORITY_WEIGHT = {
    ItemPriority.URGENT: 0,
    ItemPriority.HIGH: 1,
    ItemPriority.MEDIUM: 2,
    ItemPriority.LOW: 3,
}


class SchedulingEngine:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.items = CalendarItemRepository(db)

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def _tz(self, user: User) -> ZoneInfo:
        try:
            return ZoneInfo(user.timezone or "UTC")
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown timezone: {user.timezone}",
            ) from exc

    @staticmethod
    def _parse_hhmm(value: str, day: date, tz: ZoneInfo) -> datetime:
        hour, minute = (int(part) for part in value.split(":"))
        return datetime.combine(day, time(hour, minute), tzinfo=tz).astimezone(UTC)

    async def _intervals(
        self,
        user: User,
        target: date,
        tz: ZoneInfo,
    ) -> list[tuple[datetime, datetime, str]]:
        day_start = datetime.combine(target, time.min, tzinfo=tz).astimezone(UTC)
        day_end = day_start + timedelta(days=1)
        result: list[tuple[datetime, datetime, str]] = []

        fixed = (
            await self.db.execute(
                select(CalendarItem).where(
                    CalendarItem.user_id == user.id,
                    CalendarItem.start_at.is_not(None),
                    CalendarItem.end_at.is_not(None),
                    CalendarItem.start_at < day_end,
                    CalendarItem.end_at > day_start,
                )
            )
        ).scalars().all()
        for event in fixed:
            result.append(
                (self._as_utc(event.start_at), self._as_utc(event.end_at), f"fixed:{event.title}")
            )

        blocks = (
            await self.db.execute(
                select(TimeBlock).where(
                    TimeBlock.user_id == user.id,
                    TimeBlock.start_at < day_end,
                    TimeBlock.end_at > day_start,
                )
            )
        ).scalars().all()
        for block in blocks:
            result.append(
                (self._as_utc(block.start_at), self._as_utc(block.end_at), f"block:{block.title}")
            )
        result.sort(key=lambda item: item[0])
        return result

    async def suggest(self, user: User, payload: SuggestionRequest) -> PlanSuggestion:
        tz = self._tz(user)
        window_start = self._parse_hhmm(user.working_hours_start, payload.plan_date, tz)
        window_end = self._parse_hhmm(user.working_hours_end, payload.plan_date, tz)
        buffer = timedelta(minutes=user.buffer_minutes or 0)
        warnings: list[str] = []

        if window_end <= window_start:
            warnings.append("Working hours end before they start; adjust availability.")
            window_end = window_start + timedelta(hours=8)

        occupied = await self._intervals(user, payload.plan_date, tz)

        # Build free slots inside working hours, respecting buffer.
        free: list[tuple[datetime, datetime]] = []
        cursor = window_start
        for start, end, _ in occupied:
            start, end = self._as_utc(start), self._as_utc(end)
            if end <= cursor or start >= window_end:
                continue
            if start > cursor:
                free.append((cursor, min(start, window_end)))
            cursor = max(cursor, end + buffer)
        if cursor < window_end:
            free.append((cursor, window_end))

        selected: list[tuple[CalendarItem, int]] = []
        for item_id in payload.task_ids:
            item = await self.items.get_owned(user.id, item_id)
            if item is None:
                continue
            minutes = payload.durations.get(item_id) or 30
            selected.append((item, max(5, min(minutes, 480))))

        def sort_key(entry):
            item, _ = entry
            due = self._as_utc(item.due_at) if item.due_at else datetime.max.replace(tzinfo=UTC)
            return (PRIORITY_WEIGHT.get(item.priority, 2), due, item.title)

        selected.sort(key=sort_key)

        blocks: list[SuggestedBlock] = []
        unscheduled: list[UnscheduledItem] = []
        for item, minutes in selected:
            needed = timedelta(minutes=minutes)
            placed = False
            for idx, (slot_start, slot_end) in enumerate(free):
                if slot_end - slot_start >= needed:
                    block_start, block_end = slot_start, slot_start + needed
                    blocks.append(
                        SuggestedBlock(
                            item_id=item.id,
                            title=item.title,
                            start_at=block_start,
                            end_at=block_end,
                            duration_minutes=minutes,
                            reason=(
                                f"{item.priority.value} priority; fits in open time"
                                + (f" before due {item.due_at:%d %b %H:%M}" if item.due_at else "")
                            ),
                        )
                    )
                    remaining = slot_end - block_end
                    if remaining > buffer:
                        free[idx] = (block_end + buffer, slot_end)
                    else:
                        free.pop(idx)
                    placed = True
                    break
            if not placed:
                unscheduled.append(
                    UnscheduledItem(
                        item_id=item.id,
                        title=item.title,
                        reason=f"No free {minutes}-minute slot within working hours.",
                    )
                )

        scheduled_hours = sum(b.duration_minutes for b in blocks) / 60
        available_hours = max(0.0, (window_end - window_start).total_seconds() / 3600)
        remaining_hours = sum(
            (payload.durations.get(u.item_id) or 30) / 60 for u in unscheduled
        )
        pressure = "high" if remaining_hours > available_hours / 2 else (
            "medium" if unscheduled else "low"
        )
        if remaining_hours > 0:
            warnings.append(f"{len(unscheduled)} task(s) could not be scheduled.")
        if scheduled_hours > available_hours:
            warnings.append("Scheduled time exceeds working hours.")

        return PlanSuggestion(
            plan_date=payload.plan_date,
            timezone=str(tz),
            blocks=blocks,
            unscheduled=unscheduled,
            workload=WorkloadSummary(
                available_hours=round(available_hours, 1),
                scheduled_hours=round(scheduled_hours, 1),
                remaining_hours=round(remaining_hours, 1),
                pressure=pressure,
                warnings=warnings,
            ),
        )

    async def apply_suggestion(
        self,
        user: User,
        payload: SuggestionRequest,
    ) -> PlanResponse:
        suggestion = await self.suggest(user, payload)
        plan = (
            await self.db.execute(
                select(DailyPlan).where(
                    DailyPlan.user_id == user.id,
                    DailyPlan.plan_date == payload.plan_date,
                )
            )
        ).scalar_one_or_none()
        if plan is None:
            plan = DailyPlan(user_id=user.id, plan_date=payload.plan_date)
            self.db.add(plan)
            await self.db.flush()
        for block in suggestion.blocks:
            self.db.add(
                TimeBlock(
                    user_id=user.id,
                    plan_id=plan.id,
                    item_id=block.item_id,
                    title=block.title,
                    start_at=block.start_at,
                    end_at=block.end_at,
                    source=BlockSource.SUGGESTED,
                )
            )
        await self.db.commit()
        return await self.get_plan(user, payload.plan_date)

    async def get_plan(self, user: User, target: date) -> PlanResponse:
        plan = (
            await self.db.execute(
                select(DailyPlan).where(
                    DailyPlan.user_id == user.id,
                    DailyPlan.plan_date == target,
                )
            )
        ).scalar_one_or_none()
        blocks: list[TimeBlockResponse] = []
        if plan:
            rows = (
                await self.db.execute(
                    select(TimeBlock).where(
                        TimeBlock.user_id == user.id,
                        TimeBlock.plan_id == plan.id,
                    ).order_by(TimeBlock.start_at.asc())
                )
            ).scalars().all()
            blocks = [TimeBlockResponse.model_validate(b) for b in rows]
        scheduled = sum(
            (self._as_utc(b.end_at) - self._as_utc(b.start_at)).total_seconds() / 3600
            for b in blocks
        )
        tz = self._tz(user)
        start = self._parse_hhmm(user.working_hours_start, target, tz)
        end = self._parse_hhmm(user.working_hours_end, target, tz)
        available = max(0.0, (end - start).total_seconds() / 3600)
        return PlanResponse(
            plan_date=target,
            notes=plan.notes if plan else None,
            blocks=blocks,
            workload=WorkloadSummary(
                available_hours=round(available, 1),
                scheduled_hours=round(scheduled, 1),
                remaining_hours=round(max(0, available - scheduled), 1),
                pressure="high" if scheduled > available else "low",
                warnings=["Scheduled time exceeds working hours."] if scheduled > available else [],
            ),
        )

    async def create_block(self, user: User, target: date, payload: BlockCreate) -> PlanResponse:
        if payload.item_id:
            item = await self.items.get_owned(user.id, payload.item_id)
            if item is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
        plan = (
            await self.db.execute(
                select(DailyPlan).where(
                    DailyPlan.user_id == user.id, DailyPlan.plan_date == target
                )
            )
        ).scalar_one_or_none()
        if plan is None:
            plan = DailyPlan(user_id=user.id, plan_date=target)
            self.db.add(plan)
            await self.db.flush()
        self.db.add(
            TimeBlock(
                user_id=user.id,
                plan_id=plan.id,
                item_id=payload.item_id,
                title=payload.title,
                start_at=payload.start_at,
                end_at=payload.end_at,
                source=BlockSource.MANUAL,
            )
        )
        await self.db.commit()
        return await self.get_plan(user, target)

    async def delete_block(self, user: User, block_id: UUID, target: date) -> PlanResponse:
        block = (
            await self.db.execute(
                select(TimeBlock).where(
                    TimeBlock.id == block_id,
                    TimeBlock.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if block is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Time block not found.",
            )
        await self.db.delete(block)
        await self.db.commit()
        return await self.get_plan(user, target)


__all__ = ["SchedulingEngine"]

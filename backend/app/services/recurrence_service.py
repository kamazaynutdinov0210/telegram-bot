"""Recurrence handling for academic and personal schedules.

Rules use an RFC5545-like subset: FREQ=DAILY|WEEKLY|MONTHLY;INTERVAL=n;
COUNT=n|UNTIL=YYYY-MM-DD;BYDAY=MO,TU,WE,TH,FR,SA,SU.

Occurrences are materialized as CalendarItem rows sharing ``series_id`` so all
existing attachment, reminder, ownership and Google-sync logic is reused.
Wall-clock time is preserved across DST by constructing local datetimes with
ZoneInfo and converting to UTC afterwards.
"""

from __future__ import annotations

import calendar as pycalendar
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.calendar import CalendarItemCreate, CalendarItemResponse, CalendarItemUpdate
from app.services.calendar_service import CalendarService

MAX_OCCURRENCES = 50

_DAY_MAP = {
    "MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6,
}


@dataclass(frozen=True)
class RecurrenceRule:
    freq: str
    interval: int
    count: int | None
    until: date | None
    byday: tuple[int, ...] | None

    def canonical(self) -> str:
        parts = [f"FREQ={self.freq}", f"INTERVAL={self.interval}"]
        if self.count:
            parts.append(f"COUNT={self.count}")
        if self.until:
            parts.append(f"UNTIL={self.until.isoformat()}")
        if self.byday:
            names = [name for name, num in _DAY_MAP.items() if num in self.byday]
            parts.append("BYDAY=" + ",".join(names))
        return ";".join(parts)


def parse_rule(rule: str) -> RecurrenceRule:
    """Parse and validate a recurrence rule string."""
    if not rule or not isinstance(rule, str):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty recurrence rule.",
        )
    parts: dict[str, str] = {}
    for segment in rule.upper().split(";"):
        if "=" not in segment:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Malformed recurrence segment: {segment}",
            )
        key, value = segment.split("=", 1)
        parts[key.strip()] = value.strip()

    freq = parts.get("FREQ", "")
    if freq not in {"DAILY", "WEEKLY", "MONTHLY"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="FREQ must be DAILY, WEEKLY or MONTHLY.",
        )
    try:
        interval = int(parts.get("INTERVAL", "1"))
        count = int(parts["COUNT"]) if "COUNT" in parts else None
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="INTERVAL/COUNT must be integers.",
        ) from exc
    if interval < 1 or (count is not None and count < 1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="INTERVAL and COUNT must be positive.",
        )
    if count and count > MAX_OCCURRENCES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"COUNT cannot exceed {MAX_OCCURRENCES}.",
        )

    until: date | None = None
    if "UNTIL" in parts:
        try:
            until = date.fromisoformat(parts["UNTIL"])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="UNTIL must be YYYY-MM-DD.",
            ) from exc

    byday: tuple[int, ...] | None = None
    if "BYDAY" in parts:
        try:
            byday = tuple(_DAY_MAP[day] for day in parts["BYDAY"].split(","))
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="BYDAY values must be MO,TU,WE,TH,FR,SA,SU.",
            ) from exc
        if freq != "WEEKLY":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="BYDAY is only supported with FREQ=WEEKLY.",
            )

    return RecurrenceRule(freq, interval, count, until, byday)


def generate_occurrences(
    start_local: datetime,
    rule: RecurrenceRule,
    tz: ZoneInfo,
    *,
    max_occurrences: int = MAX_OCCURRENCES,
) -> list[datetime]:
    """Return UTC occurrence times, preserving the local wall clock."""
    start_date = start_local.date()
    wall_time = start_local.time().replace(tzinfo=tz)
    candidates: list[date] = []

    if rule.freq == "DAILY":
        for i in range(max_occurrences):
            candidates.append(start_date + timedelta(days=rule.interval * i))
    elif rule.freq == "WEEKLY":
        weekdays = rule.byday or (start_date.weekday(),)
        # Span enough weeks to cover the cap even with sparse BYDAY.
        for week_index in range(max_occurrences + 1):
            week_start = start_date + timedelta(weeks=rule.interval * week_index)
            for wd in sorted(weekdays):
                candidate = week_start + timedelta(days=(wd - week_start.weekday()) % 7)
                if candidate >= start_date:
                    candidates.append(candidate)
    else:  # MONTHLY
        year, month = start_date.year, start_date.month
        for _ in range(max_occurrences):
            last_day = pycalendar.monthrange(year, month)[1]
            day = min(start_date.day, last_day)
            candidates.append(date(year, month, day))
            month += rule.interval
            while month > 12:
                month -= 12
                year += 1

    unique_dates = sorted(set(candidates))
    limit = rule.count or max_occurrences
    result: list[datetime] = []
    for day in unique_dates:
        if rule.until and day > rule.until:
            break
        if len(result) >= limit:
            break
        local = datetime.combine(day, wall_time)
        result.append(local.astimezone(UTC))
    return result


class RecurrenceService:
    def __init__(self, db: AsyncSession, settings) -> None:
        self.db = db
        self.calendar = CalendarService(db, settings)
        self.repo = CalendarItemRepository(db)

    def _tz(self, tz_name: str) -> ZoneInfo:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown IANA timezone: {tz_name}",
            ) from exc

    async def create_series(
        self,
        user: User,
        payload: CalendarItemCreate,
        rule_text: str,
    ) -> list[CalendarItemResponse]:
        rule = parse_rule(rule_text)
        tz = self._tz(payload.timezone or user.timezone)
        anchor = payload.start_at or payload.due_at
        if anchor is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A recurring item needs a start_at or due_at.",
            )
        anchor_local = self._as_local(anchor, tz)
        occurrences = generate_occurrences(anchor_local, rule, tz)
        if not occurrences:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rule produced no occurrences.",
            )

        series_id = uuid4()
        created: list[CalendarItemResponse] = []
        for index, occ_start in enumerate(occurrences):
            shifted = payload.model_copy(deep=True)
            delta = occ_start - occurrences[0]
            if shifted.start_at:
                shifted.start_at = shifted.start_at + delta
            if shifted.end_at:
                shifted.end_at = shifted.end_at + delta
            if shifted.due_at:
                shifted.due_at = shifted.due_at + delta
            if shifted.remind_at:
                shifted.remind_at = shifted.remind_at + delta

            response = await self.calendar.create_item(user, shifted)
            item = await self.repo.get_owned(user.id, UUID(str(response.id)))
            assert item is not None
            item.series_id = series_id
            item.is_occurrence = index > 0
            if index == 0:
                item.recurrence_rule = rule.canonical()
                item.is_exception = False
            await self.db.commit()
            created.append(await self.calendar.get_item(user, item.id))
        return created

    @staticmethod
    def _as_local(dt: datetime, tz: ZoneInfo) -> datetime:
        return dt.astimezone(tz) if dt.tzinfo else dt.replace(tzinfo=tz)

    async def list_series(self, user: User, series_id: UUID) -> list[CalendarItemResponse]:
        items = await self.repo.list_series(user.id, series_id)
        return [self.calendar.to_item_response(item, user.id) for item in items]

    async def get_master(self, user: User, item_id: UUID) -> CalendarItem:
        item = await self.calendar.get_owned_item_or_404(user, item_id)
        if not item.series_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Item is not part of a recurring series.",
            )
        return item

    async def update_occurrence(
        self,
        user: User,
        item_id: UUID,
        payload: CalendarItemUpdate,
    ) -> CalendarItemResponse:
        """Edit a single occurrence without touching its siblings."""
        await self.get_master(user, item_id)
        await self.calendar.update_item(user, item_id, payload)
        item = await self.repo.get_owned(user.id, item_id)
        assert item is not None
        item.is_exception = True
        await self.db.commit()
        return await self.calendar.get_item(user, item_id)

    async def cancel_occurrence(self, user: User, item_id: UUID) -> CalendarItemResponse:
        await self.get_master(user, item_id)
        await self.calendar.update_item(
            user,
            item_id,
            CalendarItemUpdate(status=ItemStatus.CANCELLED),
        )
        item = await self.repo.get_owned(user.id, item_id)
        assert item is not None
        item.is_exception = True
        await self.db.commit()
        return await self.calendar.get_item(user, item_id)

    async def update_series(
        self,
        user: User,
        series_id: UUID,
        payload: CalendarItemUpdate,
    ) -> list[CalendarItemResponse]:
        """Apply non-date changes to every occurrence in the series."""
        items = await self.repo.list_series(user.id, series_id)
        if not items:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found.")
        data = payload.model_dump(exclude_unset=True)
        for field in ("start_at", "end_at", "due_at", "remind_at", "all_day", "timezone"):
            data.pop(field, None)
        for item in items:
            for field, value in data.items():
                setattr(item, field, value)
            if user.google_calendar_connected:
                item.google_sync_status = "pending_push"
        await self.db.commit()
        return await self.list_series(user, series_id)

    async def delete_series(self, user: User, series_id: UUID) -> None:
        items = await self.repo.list_series(user.id, series_id)
        for item in items:
            await self.calendar.delete_item(user, item.id)


__all__ = ["RecurrenceService", "RecurrenceRule", "parse_rule", "generate_occurrences"]

"""Timezone correctness: store UTC, convert per user timezone, DST boundaries.

Covers Phase 4: multiple user zones, DST spring-forward (nonexistent local
times), DST fall-back (ambiguous times), midnight boundaries, all-day events.

Note: the test database is SQLite, which returns datetimes as naive UTC
(tzinfo stripped on storage). Assertions therefore compare naive UTC values.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import CalendarItem, ItemType
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.services.calendar_service import CalendarService


async def _seed_user(db: AsyncSession, timezone: str = "UTC", telegram_id: int = 1) -> User:
    user = User(telegram_id=telegram_id, timezone=timezone)
    db.add(user)
    await db.flush()
    return user


def _item_payload(
    *,
    title: str,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    due_at: datetime | None = None,
    timezone: str = "UTC",
    all_day: bool = False,
) -> CalendarItemCreate:
    return CalendarItemCreate(
        title=title,
        item_type=ItemType.EVENT,
        start_at=start_at,
        end_at=end_at,
        due_at=due_at,
        all_day=all_day,
        timezone=timezone,
    )


@pytest.mark.asyncio
async def test_utc_stored_converted_per_user_timezone(
    db_session: AsyncSession, test_settings: Settings
) -> None:
    # Same nominal 9:00 local time in two zones -> different stored UTC.
    alice = await _seed_user(db_session, timezone="America/New_York", telegram_id=1)
    bob = await _seed_user(db_session, timezone="Asia/Tokyo", telegram_id=2)
    svc = CalendarService(db_session, test_settings)

    ny_9am = datetime(2026, 6, 15, 9, 0, tzinfo=ZoneInfo("America/New_York"))  # EDT = UTC-4
    tokyo_9am = datetime(2026, 6, 15, 9, 0, tzinfo=ZoneInfo("Asia/Tokyo"))  # JST = UTC+9

    item_a = await svc.create_item(
        alice,
        _item_payload(
            title="NY standup",
            start_at=ny_9am,
            end_at=ny_9am + timedelta(hours=1),
            timezone="America/New_York",
        ),
    )
    item_b = await svc.create_item(
        bob,
        _item_payload(
            title="Tokyo standup",
            start_at=tokyo_9am,
            end_at=tokyo_9am + timedelta(hours=1),
            timezone="Asia/Tokyo",
        ),
    )

    stored_a = (
        await db_session.execute(select(CalendarItem).where(CalendarItem.id == item_a.id))
    ).scalar_one()

    # New York 9:00 EDT = 13:00 UTC; Tokyo 9:00 JST = 00:00 UTC (same day).
    assert stored_a.start_at == datetime(2026, 6, 15, 13, 0)
    assert stored_a.timezone == "America/New_York"

    stored_b = (
        await db_session.execute(select(CalendarItem).where(CalendarItem.id == item_b.id))
    ).scalar_one()
    assert stored_b.start_at == datetime(2026, 6, 15, 0, 0)
    assert stored_b.timezone == "Asia/Tokyo"


@pytest.mark.asyncio
async def test_dst_spring_forward_nonexistent_local_time(
    db_session: AsyncSession, test_settings: Settings
) -> None:
    # America/New_York 2026-03-08 springs forward at 2:00 -> 2:30 does not exist.
    user = await _seed_user(db_session, timezone="America/New_York", telegram_id=3)
    svc = CalendarService(db_session, test_settings)

    # fold=0: interpreted against the pre-transition offset; must not crash.
    nonexistent = datetime(2026, 3, 8, 2, 30, tzinfo=ZoneInfo("America/New_York"))
    item = await svc.create_item(
        user,
        _item_payload(
            title="missing 2:30", start_at=nonexistent, timezone="America/New_York"
        ),
    )
    stored = await svc.repo.get_owned(user.id, item.id)
    assert stored is not None
    assert stored.timezone == "America/New_York"
    # fold=0 -> interpreted as EST (UTC-5): 2:30 local = 07:30 UTC (stored naive).
    assert stored.start_at == datetime(2026, 3, 8, 7, 30)


@pytest.mark.asyncio
async def test_dst_fall_back_ambiguous_local_time(
    db_session: AsyncSession, test_settings: Settings
) -> None:
    # America/New_York 2026-11-01 falls back at 2:00 -> 1:30 occurs twice.
    user = await _seed_user(db_session, timezone="America/New_York", telegram_id=4)
    svc = CalendarService(db_session, test_settings)

    ambiguous = datetime(2026, 11, 1, 1, 30, tzinfo=ZoneInfo("America/New_York"))
    item = await svc.create_item(
        user,
        _item_payload(
            title="ambiguous 1:30", start_at=ambiguous, timezone="America/New_York"
        ),
    )
    stored = await svc.repo.get_owned(user.id, item.id)
    assert stored is not None
    assert stored.timezone == "America/New_York"
    # fold=0 -> interpreted as EDT (UTC-4): 1:30 local = 05:30 UTC (stored naive).
    assert stored.start_at == datetime(2026, 11, 1, 5, 30)


@pytest.mark.asyncio
async def test_midnight_boundary_and_all_day(
    db_session: AsyncSession, test_settings: Settings
) -> None:
    user = await _seed_user(db_session, timezone="America/Los_Angeles", telegram_id=5)
    svc = CalendarService(db_session, test_settings)

    # All-day event anchored to local midnight, stored as UTC range.
    local_midnight = datetime(2026, 12, 25, 0, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
    item = await svc.create_item(
        user,
        _item_payload(
            title="Christmas all day",
            start_at=local_midnight,
            end_at=local_midnight + timedelta(days=1),
            all_day=True,
            timezone="America/Los_Angeles",
        ),
    )
    stored = await svc.repo.get_owned(user.id, item.id)
    assert stored is not None
    assert stored.timezone == "America/Los_Angeles"
    assert stored.all_day is True
    # LA on Dec 25 is PST = UTC-8, so local midnight = 08:00 UTC (stored naive).
    assert stored.start_at == datetime(2026, 12, 25, 8, 0)
    assert stored.end_at == datetime(2026, 12, 26, 8, 0)

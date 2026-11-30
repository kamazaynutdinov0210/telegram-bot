"""Deterministic scheduling: fixed events, priority, deadlines, DST, ownership."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import ItemPriority
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.schemas.planner import BlockCreate, SuggestionRequest
from app.services.calendar_service import CalendarService
from app.services.scheduling_engine import SchedulingEngine

NY = ZoneInfo("America/New_York")


async def _user(db: AsyncSession, tg: int, tz: str = "UTC") -> User:
    user = User(
        telegram_id=tg,
        timezone=tz,
        working_hours_start="09:00",
        working_hours_end="17:00",
        buffer_minutes=15,
    )
    db.add(user)
    await db.flush()
    return user


@pytest.mark.asyncio
async def test_scheduling_respects_fixed_events_priority_and_deadlines(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = await _user(db_session, 90001)
    svc = CalendarService(db_session, test_settings)

    await svc.create_item(user, CalendarItemCreate(
        title="Fixed lecture",
        start_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        end_at=datetime(2026, 12, 1, 11, 0, tzinfo=UTC),
    ))
    low = await svc.create_item(user, CalendarItemCreate(
        title="Low task", item_type="task", priority=ItemPriority.LOW,
        due_at=datetime(2026, 12, 3, 17, 0, tzinfo=UTC),
    ))
    urgent = await svc.create_item(user, CalendarItemCreate(
        title="Urgent task", item_type="assignment", priority=ItemPriority.URGENT,
        due_at=datetime(2026, 12, 1, 18, 0, tzinfo=UTC),
    ))

    engine = SchedulingEngine(db_session, test_settings)
    suggestion = await engine.suggest(user, SuggestionRequest(
        plan_date=date(2026, 12, 1),
        task_ids=[UUID(str(low.id)), UUID(str(urgent.id))],
        durations={UUID(str(low.id)): 60, UUID(str(urgent.id)): 30},
    ))

    assert [b.title for b in suggestion.blocks] == ["Urgent task", "Low task"]
    assert suggestion.blocks[0].start_at.hour == 9  # before fixed event
    assert suggestion.blocks[1].start_at.hour == 11  # after 10-11 lecture + buffer
    assert "priority" in suggestion.blocks[0].reason
    assert "Fixed lecture" not in [b.title for b in suggestion.blocks]


@pytest.mark.asyncio
async def test_scheduling_reports_unscheduled_when_time_is_insufficient(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = await _user(db_session, 90002)
    svc = CalendarService(db_session, test_settings)
    tasks = []
    for i in range(6):
        created = await svc.create_item(user, CalendarItemCreate(
            title=f"Task {i}", item_type="task",
            due_at=datetime(2026, 12, 2, 17, 0, tzinfo=UTC),
        ))
        tasks.append(UUID(str(created.id)))

    engine = SchedulingEngine(db_session, test_settings)
    suggestion = await engine.suggest(user, SuggestionRequest(
        plan_date=date(2026, 12, 2),
        task_ids=tasks,
        durations={task_id: 90 for task_id in tasks},
    ))
    assert len(suggestion.unscheduled) > 0
    assert suggestion.workload.pressure in ("medium", "high")
    assert suggestion.workload.warnings


@pytest.mark.asyncio
async def test_scheduling_dst_keeps_local_working_hours(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = await _user(db_session, 90003, tz="America/New_York")
    svc = CalendarService(db_session, test_settings)
    task = await svc.create_item(user, CalendarItemCreate(
        title="DST task", item_type="task",
        due_at=datetime(2026, 3, 8, 20, 0, tzinfo=NY),
    ))

    engine = SchedulingEngine(db_session, test_settings)
    suggestion = await engine.suggest(user, SuggestionRequest(
        plan_date=date(2026, 3, 8),
        task_ids=[UUID(str(task.id))],
        durations={UUID(str(task.id)): 30},
    ))
    block = suggestion.blocks[0]
    assert block.start_at.astimezone(NY).hour == 9  # local 09:00 preserved
    assert block.start_at.astimezone(UTC).hour == 13  # 09:00 EDT = 13:00 UTC


@pytest.mark.asyncio
async def test_time_block_ownership(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    alice = await _user(db_session, 90004)
    bob = await _user(db_session, 90005)
    engine = SchedulingEngine(db_session, test_settings)

    result = await engine.create_block(alice, date(2026, 12, 4), BlockCreate(
        title="Private block",
        start_at=datetime(2026, 12, 4, 9, 0, tzinfo=UTC),
        end_at=datetime(2026, 12, 4, 10, 0, tzinfo=UTC),
    ))
    assert len(result.blocks) == 1
    block_id = result.blocks[0].id

    with pytest.raises(HTTPException) as exc:
        await engine.delete_block(bob, UUID(str(block_id)), date(2026, 12, 4))
    assert exc.value.status_code == 404

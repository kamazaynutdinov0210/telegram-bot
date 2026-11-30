"""Recurrence parsing, DST-safe generation, and series operations."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate, CalendarItemUpdate
from app.services.recurrence_service import (
    RecurrenceService,
    generate_occurrences,
    parse_rule,
)

NY = ZoneInfo("America/New_York")


def test_parse_rule_and_rejects_invalid() -> None:
    rule = parse_rule("FREQ=WEEKLY;INTERVAL=2;COUNT=4;BYDAY=MO,WE")
    assert rule.freq == "WEEKLY" and rule.interval == 2 and rule.count == 4
    assert rule.byday == (0, 2)
    with pytest.raises(HTTPException):
        parse_rule("FREQ=YEARLY")
    with pytest.raises(HTTPException):
        parse_rule("FREQ=DAILY;BYDAY=MO")


def test_daily_count_and_until() -> None:
    start = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    rule = parse_rule("FREQ=DAILY;INTERVAL=2;COUNT=3")
    dates = generate_occurrences(start, rule, ZoneInfo("UTC"))
    assert [d.date().isoformat() for d in dates] == ["2026-12-01", "2026-12-03", "2026-12-05"]

    until_rule = parse_rule("FREQ=DAILY;UNTIL=2026-12-03")
    until_dates = generate_occurrences(start, until_rule, ZoneInfo("UTC"))
    assert len(until_dates) == 3


def test_weekly_byday() -> None:
    start = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)  # Tuesday
    rule = parse_rule("FREQ=WEEKLY;INTERVAL=1;COUNT=4;BYDAY=MO,WE,FR")
    dates = generate_occurrences(start, rule, ZoneInfo("UTC"))
    assert [d.astimezone(UTC).strftime("%a") for d in dates] == ["Wed", "Fri", "Mon", "Wed"]


def test_weekly_across_dst_preserves_local_time() -> None:
    # DST starts 2026-03-08 in New York: 09:00 local shifts from 14:00Z to 13:00Z.
    start_local = datetime(2026, 3, 1, 9, 0, tzinfo=NY)
    rule = parse_rule("FREQ=WEEKLY;COUNT=2")
    dates = generate_occurrences(start_local, rule, NY)
    assert [d.astimezone(UTC).hour for d in dates] == [14, 13]
    assert [d.astimezone(NY).hour for d in dates] == [9, 9]


def test_monthly_clamps_short_months() -> None:
    start = datetime(2026, 1, 31, 9, 0, tzinfo=UTC)
    rule = parse_rule("FREQ=MONTHLY;INTERVAL=1;COUNT=3")
    dates = generate_occurrences(start, rule, ZoneInfo("UTC"))
    assert [d.day for d in dates] == [31, 28, 31]


@pytest.mark.asyncio
async def test_series_occurrence_and_series_edits(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = User(telegram_id=84001, timezone="UTC")
    db_session.add(user)
    await db_session.flush()
    svc = RecurrenceService(db_session, test_settings)

    created = await svc.create_series(
        user,
        CalendarItemCreate(
            title="Study group",
            item_type="event",
            start_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
            end_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        ),
        "FREQ=WEEKLY;COUNT=3",
    )
    assert len(created) == 3
    assert created[0].recurrence_rule == "FREQ=WEEKLY;INTERVAL=1;COUNT=3"
    assert all(item.series_id == created[0].series_id for item in created)
    series_id = created[0].series_id
    assert series_id is not None

    # Single-occurrence edit does not change siblings.
    changed = await svc.update_occurrence(
        user,
        UUID(str(created[1].id)),
        CalendarItemUpdate(title="Moved study session"),
    )
    assert changed.title == "Moved study session"
    assert changed.is_exception is True
    siblings = await svc.list_series(user, series_id)
    assert [i.title for i in siblings].count("Study group") == 2

    # Series-wide edit changes all occurrences.
    await svc.update_series(user, series_id, CalendarItemUpdate(priority="high"))
    siblings = await svc.list_series(user, series_id)
    assert all(i.priority.value == "high" for i in siblings)

    # Cancel one occurrence, then delete the whole series.
    cancelled = await svc.cancel_occurrence(user, UUID(str(created[0].id)))
    assert cancelled.status.value == "cancelled"
    await svc.delete_series(user, series_id)
    assert await svc.list_series(user, series_id) == []


@pytest.mark.asyncio
async def test_series_endpoints_owner_scoped(client: AsyncClient) -> None:
    from tests.conftest import build_signed_init_data

    async def auth(tg_id: int):
        init = build_signed_init_data({"id": tg_id, "username": f"r{tg_id}"})
        resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    alice = await auth(84002)
    bob = await auth(84003)
    resp = await client.post(
        "/api/v1/items/recurring",
        headers=alice,
        json={
            "title": "Recurring lecture",
            "item_type": "event",
            "start_at": "2026-12-10T09:00:00Z",
            "recurrence_rule": "FREQ=WEEKLY;COUNT=2",
        },
    )
    assert resp.status_code == 201, resp.text
    series_id = resp.json()[0]["series_id"]

    alice_series = await client.get(f"/api/v1/items/series/{series_id}", headers=alice)
    bob_series = await client.get(f"/api/v1/items/series/{series_id}", headers=bob)
    assert alice_series.status_code == 200
    assert bob_series.status_code == 200
    assert bob_series.json() == []  # owner filter hides Alice's series

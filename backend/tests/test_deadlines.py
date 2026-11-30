"""Deadline intelligence: thresholds, clusters, dismissal, ownership, no mutation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.schemas.deadline import DeadlineSettingsUpdate
from app.services.calendar_service import CalendarService
from app.services.deadline_service import DeadlineService

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


async def _user(db: AsyncSession, tg_id: int) -> User:
    user = User(telegram_id=tg_id, timezone="UTC")
    db.add(user)
    await db.flush()
    return user


@pytest.mark.asyncio
async def test_upcoming_overdue_and_cluster(db_session: AsyncSession, test_settings) -> None:
    user = await _user(db_session, 83001)
    svc = CalendarService(db_session, test_settings)

    await svc.create_item(user, CalendarItemCreate(
        title="Overdue essay", item_type="assignment",
        due_at=NOW - timedelta(days=2),
    ))
    await svc.create_item(user, CalendarItemCreate(
        title="Tomorrow lab", item_type="assignment",
        due_at=NOW + timedelta(hours=12),
    ))
    for i in range(3):
        await svc.create_item(user, CalendarItemCreate(
            title=f"Cluster item {i}", item_type="task",
            due_at=NOW + timedelta(days=2, hours=1),
        ))

    result = await DeadlineService(db_session).analyze(user, now=NOW)
    kinds = [w.kind for w in result.warnings]
    assert "overdue" in kinds
    assert "upcoming" in kinds
    assert "cluster" in kinds
    assert result.overdue >= 1
    assert result.clusters >= 1
    assert any(
        "Split it into steps" in suggestion
        for w in result.warnings
        for suggestion in w.suggestions
    )

    # Analysis never mutates deadlines.
    due_values = [row.due_at for row in (await db_session.execute(select(CalendarItem))).scalars()]
    assert any(
        (d.replace(tzinfo=UTC) if d.tzinfo is None else d) == NOW - timedelta(days=2)
        for d in due_values
    )


@pytest.mark.asyncio
async def test_thresholds_and_dismissal(db_session: AsyncSession, test_settings) -> None:
    user = await _user(db_session, 83002)
    svc = CalendarService(db_session, test_settings)
    await svc.create_item(user, CalendarItemCreate(
        title="Far away exam", item_type="exam",
        due_at=NOW + timedelta(hours=40),
    ))

    deadline = DeadlineService(db_session)
    # Default exam threshold is 72h, so 40h is upcoming.
    first = await deadline.analyze(user, now=NOW)
    assert any(w.kind == "upcoming" for w in first.warnings)

    # Raise threshold; the warning disappears.
    await deadline.update_settings(user, DeadlineSettingsUpdate(upcoming_hours={"exam": 1}))
    second = await deadline.analyze(user, now=NOW)
    assert not any(w.kind == "upcoming" for w in second.warnings)

    # Dismissal is deterministic and idempotent for a warning that exists.
    await deadline.update_settings(user, DeadlineSettingsUpdate(upcoming_hours={"exam": 72}))
    third = await deadline.analyze(user, now=NOW)
    warning = next(w for w in third.warnings if w.kind == "upcoming")
    await deadline.dismiss(user, warning.id, now=NOW)
    fourth = await deadline.analyze(user, now=NOW)
    assert warning.id not in [w.id for w in fourth.warnings]


@pytest.mark.asyncio
async def test_dismiss_foreign_warning_fails(db_session: AsyncSession, test_settings) -> None:
    user = await _user(db_session, 83003)
    deadline = DeadlineService(db_session)
    with pytest.raises(Exception) as exc:
        await deadline.dismiss(user, "not-a-real-warning")
    assert getattr(exc.value, "status_code", None) == 404


@pytest.mark.asyncio
async def test_deadline_endpoints_owner_scoped(client: AsyncClient) -> None:
    from tests.conftest import build_signed_init_data

    async def auth(tg_id: int):
        init = build_signed_init_data({"id": tg_id, "username": f"d{tg_id}"})
        resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    alice = await auth(83004)
    bob = await auth(83005)
    await client.post("/api/v1/items", headers=alice, json={
        "title": "Alice only", "item_type": "assignment",
        "due_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
    })

    alice_analysis = (await client.get("/api/v1/deadlines/analysis", headers=alice)).json()
    bob_analysis = (await client.get("/api/v1/deadlines/analysis", headers=bob)).json()
    assert any(w["title"] == "Alice only" for w in alice_analysis["warnings"])
    assert not any(w["title"] == "Alice only" for w in bob_analysis["warnings"])

    settings_resp = await client.patch(
        "/api/v1/deadlines/settings", headers=bob, json={"enabled": False}
    )
    assert settings_resp.status_code == 200
    assert settings_resp.json()["enabled"] is False
    assert (await client.get("/api/v1/deadlines/analysis", headers=bob)).json()["warnings"] == []

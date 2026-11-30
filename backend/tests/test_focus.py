"""Focus mode: lifecycle, timing, ownership, and settings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import CalendarItem
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.schemas.focus import FocusSettingsUpdate
from app.services.calendar_service import CalendarService
from app.services.focus_service import FocusService


async def _seed_item(db: AsyncSession, settings: Settings, owner: User) -> CalendarItem:
    svc = CalendarService(db, settings)
    resp = await svc.create_item(owner, CalendarItemCreate(title="Essay", item_type="assignment"))
    return (await svc.repo.get_owned(owner.id, UUID(str(resp.id))))  # type: ignore[return-value]


@pytest.mark.asyncio
async def test_focus_lifecycle_and_timing(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = User(telegram_id=85001)
    db_session.add(user)
    await db_session.flush()
    item = await _seed_item(db_session, test_settings, user)

    service = FocusService(db_session, test_settings)
    session = await service.start(user, item_id=item.id, session_minutes=25)
    assert session.status.value == "active"
    assert session.item_title == "Essay"
    assert session.planned_minutes == 25

    # Only one active session per user.
    with pytest.raises(HTTPException) as duplicate:
        await service.start(user)
    assert duplicate.value.status_code == 409

    paused = await service.pause(user, UUID(str(session.id)))
    assert paused.status.value == "paused"
    resumed = await service.resume(user, UUID(str(session.id)))
    assert resumed.status.value == "active"

    # Simulate elapsed time by moving the persisted timestamps backwards.
    from app.models.focus_session import FocusSession

    record = (
        await db_session.execute(
            select(FocusSession).where(FocusSession.id == UUID(str(session.id)))
        )
    ).scalar_one()
    record.started_at = datetime.now(UTC) - timedelta(minutes=10)
    record.resumed_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()

    after = await service.get_active(user)
    assert after is not None and after.elapsed_seconds >= 300

    finished = await service.finish(user, UUID(str(session.id)))
    assert finished.status.value == "completed"
    assert finished.ended_at is not None
    assert await service.get_active(user) is None
    assert len(await service.history(user)) == 1


@pytest.mark.asyncio
async def test_focus_ownership_and_settings(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    alice = User(telegram_id=85002)
    bob = User(telegram_id=85003)
    db_session.add_all([alice, bob])
    await db_session.flush()
    item = await _seed_item(db_session, test_settings, alice)

    alice_focus = FocusService(db_session, test_settings)
    bob_focus = FocusService(db_session, test_settings)

    with pytest.raises(HTTPException) as exc:
        await bob_focus.start(bob, item_id=item.id)
    assert exc.value.status_code == 404

    session = await alice_focus.start(alice, item_id=item.id)
    with pytest.raises(HTTPException) as pause_exc:
        await bob_focus.pause(bob, UUID(str(session.id)))
    assert pause_exc.value.status_code == 404

    settings = await alice_focus.update_settings(
        alice,
        FocusSettingsUpdate(session_minutes=40, break_minutes=10, record_completed=False),
    )
    assert settings.session_minutes == 40
    await alice_focus.finish(alice, UUID(str(session.id)))
    assert await alice_focus.history(alice) == []  # recording disabled


@pytest.mark.asyncio
async def test_focus_endpoints_owner_scoped(client: AsyncClient) -> None:
    from tests.conftest import build_signed_init_data

    async def auth(tg_id: int):
        init = build_signed_init_data({"id": tg_id, "username": f"f{tg_id}"})
        resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    alice = await auth(85004)
    bob = await auth(85005)
    created = await client.post("/api/v1/focus/start", headers=alice, json={})
    assert created.status_code == 200
    session_id = created.json()["id"]

    assert (await client.get("/api/v1/focus/active", headers=alice)).json()["id"] == session_id
    assert (await client.get("/api/v1/focus/active", headers=bob)).json() is None
    bob_pause = await client.post(f"/api/v1/focus/{session_id}/pause", headers=bob)
    alice_pause = await client.post(f"/api/v1/focus/{session_id}/pause", headers=alice)
    alice_finish = await client.post(f"/api/v1/focus/{session_id}/finish", headers=alice)
    assert bob_pause.status_code == 404
    assert alice_pause.status_code == 200
    assert alice_finish.status_code == 200

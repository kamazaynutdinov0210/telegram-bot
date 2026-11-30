"""Global search: ownership, filters, history, validation."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.services.calendar_service import CalendarService
from app.services.search_service import SearchService


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"s{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_search_is_owner_scoped_and_records_history(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    alice = User(telegram_id=88001, timezone="UTC")
    bob = User(telegram_id=88002, timezone="UTC")
    db_session.add_all([alice, bob])
    await db_session.flush()

    svc = CalendarService(db_session, test_settings)
    await svc.create_item(alice, CalendarItemCreate(
        title="Networking lecture notes", item_type="assignment", notes="OSI model",
    ))

    alice_result = await SearchService(db_session).search(alice, "networking")
    assert alice_result.total == 1
    assert alice_result.results[0].title == "Networking lecture notes"
    assert "networking" in [h.lower() for h in alice_result.history]

    bob_result = await SearchService(db_session).search(bob, "networking")
    assert bob_result.total == 0


@pytest.mark.asyncio
async def test_search_endpoint_filters_and_validation(client: AsyncClient) -> None:
    headers = await _auth(client, 88003)
    created = await client.post("/api/v1/items", headers=headers, json={
        "title": "Database midterm", "item_type": "exam", "priority": "high",
        "course_name": "CS301",
    })
    assert created.status_code == 201

    ok = await client.get("/api/v1/search", headers=headers, params={"q": "database"})
    assert ok.status_code == 200
    assert ok.json()["total"] >= 1

    filtered = await client.get("/api/v1/search", headers=headers, params={
        "q": "database", "priority": "low",
    })
    assert filtered.json()["total"] == 0

    bad = await client.get("/api/v1/search", headers=headers, params={"q": "a"})
    assert bad.status_code == 422

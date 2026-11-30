"""Date detail includes pending reminders for that date's items."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import build_signed_init_data


async def _auth(client: AsyncClient, tg_id: int):
    init = build_signed_init_data({"id": tg_id, "username": f"user{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_date_detail_lists_pending_reminders(client: AsyncClient) -> None:
    headers = await _auth(client, 82001)
    created = await client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": "Physics Final",
            "item_type": "exam",
            "start_at": "2026-12-15T09:00:00Z",
            "remind_at": "2026-12-15T08:30:00Z",
        },
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    detail = await client.get("/api/v1/dates/2026-12-15", headers=headers)
    assert detail.status_code == 200
    data = detail.json()
    assert len(data["reminders"]) == 1
    assert data["reminders"][0]["item_id"] == item_id
    assert data["reminders"][0]["status"] == "pending"

    # Completing the item cancels the reminder; it must disappear from the date.
    await client.post(f"/api/v1/items/{item_id}/complete", headers=headers)
    after = await client.get("/api/v1/dates/2026-12-15", headers=headers)
    assert after.json()["reminders"] == []


@pytest.mark.asyncio
async def test_date_detail_reminders_scoped_to_owner(client: AsyncClient) -> None:
    alice = await _auth(client, 82002)
    bob = await _auth(client, 82003)
    await client.post(
        "/api/v1/items",
        headers=alice,
        json={
            "title": "Private lecture",
            "start_at": "2026-12-16T10:00:00Z",
            "remind_at": "2026-12-16T09:30:00Z",
        },
    )
    bob_detail = await client.get("/api/v1/dates/2026-12-16", headers=bob)
    assert bob_detail.json()["reminders"] == []

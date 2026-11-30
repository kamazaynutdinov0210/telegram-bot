"""Notification center: ownership, filters, cancel and snooze."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"n{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_notification_center_owner_scoped(client: AsyncClient) -> None:
    alice = await _auth(client, 89101)
    bob = await _auth(client, 89102)

    created = await client.post("/api/v1/items", headers=alice, json={
        "title": "Reminder target",
        "item_type": "assignment",
        "due_at": "2026-12-25T10:00:00Z",
        "remind_at": "2026-12-25T08:00:00Z",
    })
    assert created.status_code == 201

    alice_list = await client.get("/api/v1/notifications", headers=alice)
    assert alice_list.status_code == 200
    assert alice_list.json()["total"] == 1
    reminder_id = alice_list.json()["items"][0]["id"]

    bob_list = await client.get("/api/v1/notifications", headers=bob)
    assert bob_list.json()["total"] == 0
    foreign_cancel = await client.post(
        f"/api/v1/notifications/{reminder_id}/cancel", headers=bob
    )
    assert foreign_cancel.status_code == 404

    snoozed = await client.post(
        f"/api/v1/notifications/{reminder_id}/snooze",
        headers=alice,
        params={"minutes": 30},
    )
    assert snoozed.status_code == 200
    assert snoozed.json()["status"] == "pending"

    cancelled = await client.post(f"/api/v1/notifications/{reminder_id}/cancel", headers=alice)
    assert cancelled.json()["status"] == "cancelled"
    filtered = await client.get(
        "/api/v1/notifications", headers=alice, params={"status": "cancelled"}
    )
    assert filtered.json()["total"] == 1

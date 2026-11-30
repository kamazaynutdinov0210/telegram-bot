"""Habits: ownership, logging, streaks, stats, skipped days, routines."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"h{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_habit_lifecycle_stats_and_ownership(client: AsyncClient) -> None:
    alice = await _auth(client, 93001)
    bob = await _auth(client, 93002)

    created = await client.post("/api/v1/habits", headers=alice, json={
        "name": "Read 20 pages", "category": "learning", "target_count": 1,
    })
    assert created.status_code == 201, created.text
    habit_id = created.json()["id"]

    assert (await client.get("/api/v1/habits", headers=bob)).json() == []
    foreign_log = await client.post(
        f"/api/v1/habits/{habit_id}/log",
        headers=bob,
        json={"log_date": datetime.now(UTC).date().isoformat(), "count": 1},
    )
    assert foreign_log.status_code == 404

    today = datetime.now(UTC).date()
    for days_ago in range(3):
        logged = await client.post(
            f"/api/v1/habits/{habit_id}/log",
            headers=alice,
            json={"log_date": (today - timedelta(days=days_ago)).isoformat(), "count": 1},
        )
        assert logged.status_code == 200

    skipped = await client.post(
        f"/api/v1/habits/{habit_id}/log",
        headers=alice,
        json={"log_date": (today - timedelta(days=5)).isoformat(), "count": 0, "skipped": True},
    )
    assert skipped.status_code == 200

    stats = await client.get(f"/api/v1/habits/{habit_id}/stats", headers=alice)
    assert stats.status_code == 200
    data = stats.json()
    assert data["current_streak"] >= 3
    assert data["skipped_days"] >= 1
    assert len(data["heatmap"]) == 30

    habits = await client.get("/api/v1/habits", headers=alice)
    assert habits.json()[0]["today_count"] == 1
    assert habits.json()[0]["streak"] >= 3


@pytest.mark.asyncio
async def test_routines_are_owner_scoped(client: AsyncClient) -> None:
    alice = await _auth(client, 93003)
    bob = await _auth(client, 93004)
    created = await client.post("/api/v1/routines", headers=alice, json={
        "name": "Morning",
        "steps": [
            {"title": "Water", "minutes": 1},
            {"title": "Stretch", "minutes": 5},
        ],
    })
    assert created.status_code == 201
    routine_id = created.json()["id"]
    assert len(created.json()["steps"]) == 2
    assert (await client.get("/api/v1/routines", headers=bob)).json() == []
    assert (await client.patch(f"/api/v1/routines/{routine_id}", headers=bob,
                               json={"name": "hacked"})).status_code == 404

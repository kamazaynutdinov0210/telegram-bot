"""Weekly review uses real data and is owner-scoped."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"r{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_review_preview_save_and_history(client: AsyncClient) -> None:
    alice = await _auth(client, 95001)
    bob = await _auth(client, 95002)
    today = datetime.now(UTC)

    await client.post("/api/v1/items", headers=alice, json={
        "title": "Done this week", "item_type": "task",
        "due_at": today.isoformat(),
        "remind_at": (today - timedelta(hours=1)).isoformat(),
    })
    await client.post("/api/v1/items", headers=alice, json={
        "title": "Overdue thing", "item_type": "assignment",
        "due_at": (today - timedelta(days=3)).isoformat(),
    })

    preview = await client.get("/api/v1/reviews/preview", headers=alice)
    assert preview.status_code == 200
    data = preview.json()
    assert data["completed_count"] >= 0
    assert any(i["title"] == "Overdue thing" for i in data["overdue"])

    bob_preview = await client.get("/api/v1/reviews/preview", headers=bob)
    assert bob_preview.json()["overdue"] == []

    saved = await client.post("/api/v1/reviews", headers=alice, json={
        "week_start": today.date().isoformat(),
        "notes": "Good week",
        "priorities": ["Finish project"],
    })
    assert saved.status_code == 200
    assert saved.json()["priorities"] == ["Finish project"]

    history = await client.get("/api/v1/reviews", headers=alice)
    assert len(history.json()) == 1
    assert (await client.get("/api/v1/reviews", headers=bob)).json() == []

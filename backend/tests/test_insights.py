"""Transparent risk scoring, dismissible suggestions and descriptive summary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"i{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_risk_suggestions_dismissal_and_summary(client: AsyncClient) -> None:
    alice = await _auth(client, 97001)
    bob = await _auth(client, 97002)
    now = datetime.now(UTC)

    created = await client.post("/api/v1/items", headers=alice, json={
        "title": "Risky assignment", "item_type": "assignment",
        "due_at": (now + timedelta(hours=6)).isoformat(),
    })
    assert created.status_code == 201

    risks = await client.get("/api/v1/insights/deadline-risk", headers=alice)
    assert risks.status_code == 200
    assert len(risks.json()) >= 1
    risk = risks.json()[0]
    assert risk["explanation"] and "available" in risk["explanation"]
    assert (await client.get("/api/v1/insights/deadline-risk", headers=bob)).json() == []

    suggestions = await client.get("/api/v1/insights/suggestions", headers=alice)
    assert suggestions.status_code == 200
    items = suggestions.json()["suggestions"]
    assert any(s["kind"] == "planning" for s in items)

    if items:
        key = items[0]["key"]
        dismissed = await client.post(
            f"/api/v1/insights/suggestions/{key}/dismiss", headers=alice
        )
        assert dismissed.status_code == 204
        after = await client.get("/api/v1/insights/suggestions", headers=alice)
        assert key not in [s["key"] for s in after.json()["suggestions"]]

    summary = await client.get("/api/v1/insights/summary", headers=alice)
    assert summary.status_code == 200
    assert "scientific" in summary.json()["note"]

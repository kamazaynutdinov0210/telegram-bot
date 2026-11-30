"""Onboarding and availability: defaults, completion, validation, samples."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.schemas.onboarding import OnboardingCompleteRequest, PlanningMode


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"o{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_validation_rejects_bad_values() -> None:
    with pytest.raises(ValidationError):
        OnboardingCompleteRequest(timezone="UTC", working_hours_start="25:00")
    with pytest.raises(ValidationError):
        OnboardingCompleteRequest(timezone="Not/AZone")


@pytest.mark.asyncio
async def test_onboarding_flow_with_samples(client: AsyncClient) -> None:
    headers = await _auth(client, 87001)
    status = await client.get("/api/v1/onboarding/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["completed"] is False

    completed = await client.post(
        "/api/v1/onboarding/complete",
        headers=headers,
        json={
            "timezone": "Asia/Singapore",
            "language": "en",
            "planning_mode": "student",
            "working_hours_start": "08:00",
            "working_hours_end": "17:00",
            "buffer_minutes": 20,
            "notification_prefs": {"reminders_enabled": True, "daily_digest": True},
            "create_sample_data": True,
        },
    )
    assert completed.status_code == 200, completed.text
    data = completed.json()
    assert data["completed"] is True
    assert data["planning_mode"] == "student"
    assert data["working_hours_start"] == "08:00"
    assert data["notification_prefs"]["daily_digest"] is True

    items = await client.get("/api/v1/items", headers=headers)
    samples = [i for i in items.json() if i["is_sample"]]
    assert len(samples) == 3

    # Availability can be adjusted independently afterwards.
    patched = await client.patch(
        "/api/v1/availability",
        headers=headers,
        json={"working_hours_start": "07:30", "buffer_minutes": 10},
    )
    assert patched.status_code == 200
    assert patched.json()["working_hours_start"] == "07:30"
    assert patched.json()["planning_mode"] == "student"


@pytest.mark.asyncio
async def test_planning_modes_are_enumerated() -> None:
    assert {m.value for m in PlanningMode} == {"student", "professional", "personal", "creator"}

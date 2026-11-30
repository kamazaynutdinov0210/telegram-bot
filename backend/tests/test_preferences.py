"""Personalization: defaults, safe token validation, per-user persistence."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.models.user import User
from app.schemas.preferences import PersonalizationPreferences, PreferencesUpdate

DEFAULT = PersonalizationPreferences()


def test_defaults_are_safe() -> None:
    assert DEFAULT.theme.value == "system"
    assert DEFAULT.card_style.value == "classic"
    assert DEFAULT.calendar_density == "comfortable"
    assert DEFAULT.reduce_motion is False


def test_rejects_unsafe_values() -> None:
    with pytest.raises(ValidationError):
        PreferencesUpdate.model_validate({"theme": "url(javascript:alert(1))"})
    with pytest.raises(ValidationError):
        PreferencesUpdate.model_validate({"card_style": "<script>"})
    with pytest.raises(ValidationError):
        PreferencesUpdate.model_validate({"custom_css": "body{background:red}"})
    with pytest.raises(ValidationError):
        PreferencesUpdate.model_validate({"category_colors": {"event": "url(x)"}})
    with pytest.raises(ValidationError):
        PreferencesUpdate.model_validate({"category_colors": {"unknown": "indigo"}})


@pytest.mark.asyncio
async def test_preferences_roundtrip_and_owner_isolation(client: AsyncClient) -> None:
    from tests.conftest import build_signed_init_data

    async def auth(tg_id: int):
        init = build_signed_init_data({"id": tg_id, "username": f"p{tg_id}"})
        resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    alice = await auth(86001)
    bob = await auth(86002)

    defaults = await client.get("/api/v1/preferences", headers=alice)
    assert defaults.status_code == 200
    assert defaults.json()["theme"] == "system"

    changed = await client.patch(
        "/api/v1/preferences",
        headers=alice,
        json={
            "theme": "dark",
            "card_style": "vivid",
            "category_colors": {"assignment": "amber"},
            "calendar_density": "compact",
            "reduce_motion": True,
        },
    )
    assert changed.status_code == 200
    data = changed.json()
    assert data["theme"] == "dark" and data["card_style"] == "vivid"
    assert data["category_colors"]["assignment"] == "amber"
    assert data["category_colors"]["event"] == "indigo"  # defaults preserved

    bob_prefs = await client.get("/api/v1/preferences", headers=bob)
    assert bob_prefs.json()["theme"] == "system"

    unsafe = await client.patch(
        "/api/v1/preferences",
        headers=alice,
        json={"custom_css": "body{display:none}"},
    )
    assert unsafe.status_code == 422


@pytest.mark.asyncio
async def test_corrupt_stored_preferences_fall_back() -> None:
    user = User(telegram_id=86003, ui_preferences={"theme": "javascript:alert(1)"})
    from app.api.v1.preferences import current_preferences

    assert current_preferences(user).theme.value == "system"

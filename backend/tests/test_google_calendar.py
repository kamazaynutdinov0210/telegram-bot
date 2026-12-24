"""Tests for Google Calendar OAuth helpers and encrypted token storage."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.integrations import state_token
from app.core.config import Settings
from app.core.security import (
    SecurityError,
    TokenCipher,
    decode_access_token,
    verify_signed_state,
)
from app.models.user import User
from app.services.google_calendar import GoogleCalendarService


def test_authorization_url_contains_expected_params(test_settings: Settings) -> None:
    user = User(telegram_id=1, id=uuid4())
    service = GoogleCalendarService(db=None, settings=test_settings, user=user)  # type: ignore[arg-type]
    url = service.authorization_url(state="opaque-state")
    assert "accounts.google.com" in url
    assert "response_type=code" in url
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "state=opaque-state" in url


def test_signed_state_roundtrip() -> None:
    from app.core.security import create_signed_state

    uid = uuid4()
    secret = "test-secret-key"
    state = create_signed_state(uid, secret, ttl_seconds=60, now_ts=1000)
    verify_signed_state(state, uid, secret, now_ts=1010)
    with pytest.raises(SecurityError):
        verify_signed_state(state, uuid4(), secret, now_ts=1010)
    with pytest.raises(SecurityError, match="expired"):
        verify_signed_state(state, uid, secret, now_ts=2000)


def test_oauth_state_jwt(test_settings: Settings) -> None:
    uid = uuid4()
    token = state_token(uid, test_settings)
    payload = decode_access_token(
        token,
        secret_key=test_settings.JWT_SECRET_KEY,
        algorithm=test_settings.JWT_ALGORITHM,
    )
    assert payload["sub"] == str(uid)
    assert payload["purpose"] == "google_oauth_state"


@pytest.mark.asyncio
async def test_tokens_are_encrypted_at_rest(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    user = User(telegram_id=2)
    db_session.add(user)
    await db_session.flush()

    cipher = TokenCipher(test_settings.OAUTH_ENCRYPTION_KEY)
    plaintext = '{"access_token":"abc","refresh_token":"xyz","expires_at":1}'
    user.encrypted_google_tokens = cipher.encrypt(plaintext)
    user.google_calendar_connected = True
    await db_session.commit()

    service = GoogleCalendarService(db=db_session, settings=test_settings, user=user)
    assert service.is_connected() is True
    tokens = service._decrypted_tokens()
    assert tokens["access_token"] == "abc"

    await service.disconnect()
    assert user.google_calendar_connected is False
    assert user.encrypted_google_tokens is None
    assert service.is_connected() is False


@pytest.mark.asyncio
async def test_oauth_state_is_not_an_api_session_token(client, test_settings: Settings) -> None:
    """The state travels through Google and browser history; it must not log in."""
    from uuid import UUID

    from tests.conftest import build_signed_init_data

    resp = await client.post(
        "/api/v1/auth/telegram",
        json={"init_data": build_signed_init_data({"id": 97001, "username": "state_u"})},
    )
    user_id = UUID(resp.json()["user"]["id"])
    state = state_token(user_id, test_settings)

    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {state}"})
    assert me.status_code == 401
    session = resp.json()["access_token"]
    ok = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {session}"})
    assert ok.status_code == 200

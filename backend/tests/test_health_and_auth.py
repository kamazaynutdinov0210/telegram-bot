import pytest
from httpx import AsyncClient

from tests.conftest import build_signed_init_data


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}


@pytest.mark.asyncio
async def test_health_ready_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected", "storage": "writable"}


@pytest.mark.asyncio
async def test_telegram_auth_and_me(client: AsyncClient) -> None:
    init_data = build_signed_init_data(
        {"id": 555123, "first_name": "Grace", "last_name": "Hopper", "username": "graceh"}
    )
    auth_resp = await client.post("/api/v1/auth/telegram", json={"init_data": init_data})
    assert auth_resp.status_code == 200
    data = auth_resp.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["telegram_id"] == 555123
    assert data["user"]["username"] == "graceh"

    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["telegram_id"] == 555123


@pytest.mark.asyncio
async def test_telegram_auth_rejects_invalid_signature(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": "user=%7B%7D&hash=bad"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_requires_bearer_token(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401

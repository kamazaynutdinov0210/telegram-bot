"""Tests for API protection middleware and error envelopes."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.middleware import RateLimiter, _client_ip
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import create_app


@asynccontextmanager
async def make_client(
    settings: Settings, db_session: AsyncSession
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client


async def test_request_id_is_generated_and_echoed(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]
    assert len(response.headers["X-Request-ID"]) == 32


async def test_supplied_request_id_is_echoed(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.get(
            "/api/v1/health", headers={"X-Request-ID": "client-req-123"}
        )
    assert response.headers["X-Request-ID"] == "client-req-123"


async def test_invalid_request_id_is_replaced(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.get(
            "/api/v1/health", headers={"X-Request-ID": "bad id with spaces"}
        )
    assert response.headers["X-Request-ID"] != "bad id with spaces"
    assert len(response.headers["X-Request-ID"]) == 32


async def test_security_headers_are_present(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.get("/api/v1/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    # HSTS and CSP are production-only.
    assert "Strict-Transport-Security" not in response.headers


async def test_http_error_envelope_preserves_detail(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["detail"] == "Not Found"
    assert body["code"] == "not_found"
    assert body["request_id"] == response.headers["X-Request-ID"]


async def test_validation_error_envelope(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    async with make_client(test_settings, db_session) as client:
        response = await client.post("/api/v1/auth/telegram", json={})
    assert response.status_code == 422
    body = response.json()
    assert isinstance(body["detail"], list)
    assert body["code"] == "validation_error"
    assert body["request_id"] == response.headers["X-Request-ID"]


async def test_oversized_body_is_rejected(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    settings = test_settings.model_copy(update={"MAX_REQUEST_BODY_MB": 1})
    async with make_client(settings, db_session) as client:
        response = await client.post(
            "/api/v1/auth/telegram",
            content=b"x" * (1024 * 1024 + 16),
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "request_too_large"
    assert body["request_id"] == response.headers["X-Request-ID"]


async def test_backup_restore_uses_separate_body_limit(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    # A 2 MB body exceeds the general 1 MB cap but is allowed for backup routes,
    # which enforce their own archive limit and authentication.
    settings = test_settings.model_copy(
        update={"MAX_REQUEST_BODY_MB": 1, "MAX_BACKUP_SIZE_MB": 10}
    )
    async with make_client(settings, db_session) as client:
        response = await client.post(
            "/api/v1/backup/restore/preview",
            content=b"x" * (2 * 1024 * 1024),
            headers={"Content-Type": "application/zip"},
        )
    assert response.status_code != 413


async def test_general_rate_limit(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    settings = test_settings.model_copy(
        update={
            "RATE_LIMIT_ENABLED": True,
            "RATE_LIMIT_REQUESTS_PER_MINUTE": 2,
            "AUTH_RATE_LIMIT_PER_MINUTE": 100,
            "REDIS_URL": "",
        }
    )
    async with make_client(settings, db_session) as client:
        first = await client.get("/api/v1/health")
        second = await client.get("/api/v1/health")
        third = await client.get("/api/v1/health")
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429
    assert third.json()["code"] == "rate_limited"
    assert third.headers["Retry-After"]
    assert third.headers["X-Request-ID"] == third.json()["request_id"]


async def test_auth_rate_limit_is_stricter(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    settings = test_settings.model_copy(
        update={
            "RATE_LIMIT_ENABLED": True,
            "RATE_LIMIT_REQUESTS_PER_MINUTE": 100,
            "AUTH_RATE_LIMIT_PER_MINUTE": 2,
            "REDIS_URL": "",
        }
    )
    async with make_client(settings, db_session) as client:
        responses = [
            await client.post("/api/v1/auth/telegram", json={"init_data": "invalid"})
            for _ in range(3)
        ]
    assert responses[0].status_code != 429
    assert responses[1].status_code != 429
    assert responses[2].status_code == 429
    assert responses[2].json()["code"] == "rate_limited"


async def test_rate_limiter_falls_back_when_redis_unreachable(
    test_settings: Settings,
) -> None:
    settings = test_settings.model_copy(
        update={"RATE_LIMIT_ENABLED": True, "REDIS_URL": "redis://127.0.0.1:1/0"}
    )
    limiter = RateLimiter(settings)
    allowed, retry_after = await limiter.hit("rl:test:127.0.0.1", limit=1)
    assert allowed is True
    assert retry_after >= 1
    await limiter.close()


async def test_unhandled_error_returns_generic_envelope(
    test_settings: Settings, db_session: AsyncSession, monkeypatch
) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    @app.get("/api/v1/_boom", include_in_schema=False)
    async def _boom() -> dict[str, str]:
        raise RuntimeError("internal secret db password hunter2")

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/v1/_boom")
    assert response.status_code == 500
    body = response.json()
    assert body["detail"] == "Internal server error."
    assert body["code"] == "internal_error"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "hunter2" not in response.text


def test_client_ip_trusts_forwarded_header_only_when_enabled() -> None:
    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"203.0.113.9, 10.0.0.1")],
        "client": ("10.0.0.5", 1234),
    }
    assert _client_ip(scope, trust_proxy=False) == "10.0.0.5"
    # Two trusted proxies (e.g. Cloudflare in front of Render): the client is
    # the second entry from the right.
    assert _client_ip(scope, trust_proxy=True, proxy_hops=2) == "203.0.113.9"


def test_client_ip_ignores_spoofed_leftmost_forwarded_entries() -> None:
    # The client sent its own "X-Forwarded-For: 1.2.3.4"; the single trusted
    # proxy appended the real address. Only the proxy-written entry counts.
    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 198.51.100.7")],
        "client": ("10.0.0.5", 1234),
    }
    assert _client_ip(scope, trust_proxy=True, proxy_hops=1) == "198.51.100.7"
    assert _client_ip(scope, trust_proxy=True) == "198.51.100.7"


async def test_webhook_fails_closed_without_secret_in_production(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    app = create_app(test_settings)
    prod_settings = test_settings.model_copy(
        update={"APP_ENV": "production", "TELEGRAM_WEBHOOK_SECRET": ""}
    )
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: prod_settings
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        response = await client.post("/api/v1/bot/webhook", json={})
    assert response.status_code == 503


async def test_webhook_rejects_wrong_secret(
    test_settings: Settings, db_session: AsyncSession
) -> None:
    settings = test_settings.model_copy(
        update={"TELEGRAM_WEBHOOK_SECRET": "expected-webhook-secret-value"}
    )
    async with make_client(settings, db_session) as client:
        response = await client.post(
            "/api/v1/bot/webhook",
            json={},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"


async def test_webhook_accepts_correct_secret(
    test_settings: Settings, db_session: AsyncSession, monkeypatch
) -> None:
    settings = test_settings.model_copy(
        update={"TELEGRAM_WEBHOOK_SECRET": "expected-webhook-secret-value"}
    )
    from app.api.v1 import bot as bot_router

    async def _noop_feed_update(*_args, **_kwargs) -> None:
        return None

    monkeypatch.setattr(bot_router.dp, "feed_update", _noop_feed_update)
    async with make_client(settings, db_session) as client:
        response = await client.post(
            "/api/v1/bot/webhook",
            json={"update_id": 1},
            headers={
                "X-Telegram-Bot-Api-Secret-Token": "expected-webhook-secret-value"
            },
        )
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


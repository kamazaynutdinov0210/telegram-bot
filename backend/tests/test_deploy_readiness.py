"""Deployment-readiness regression tests."""

from __future__ import annotations

import pytest

from app.bot.setup import ensure_polling_allowed, register_webhook
from app.core.config import Settings

PLAIN = "postgresql://chronomate:strong-password-123@dpg-abc123-a/chronomate"


@pytest.mark.parametrize(
    "raw",
    [PLAIN, "postgres://chronomate:strong-password-123@dpg-abc123-a/chronomate"],
)
def test_plain_postgres_url_is_normalised_to_asyncpg(raw: str) -> None:
    settings = Settings(DATABASE_URL=raw)
    assert settings.DATABASE_URL == (
        "postgresql+asyncpg://chronomate:strong-password-123@dpg-abc123-a/chronomate"
    )


def test_sync_url_is_derived_when_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_SYNC_URL", raising=False)
    settings = Settings(_env_file=None, DATABASE_URL=PLAIN)
    assert settings.DATABASE_SYNC_URL == (
        "postgresql+psycopg://chronomate:strong-password-123@dpg-abc123-a/chronomate"
    )


def test_explicit_sync_url_is_kept() -> None:
    explicit = "postgresql+psycopg://other:another-password-1@db:5432/other"
    settings = Settings(DATABASE_URL=PLAIN, DATABASE_SYNC_URL=explicit)
    assert settings.DATABASE_SYNC_URL == explicit


def test_plain_sync_url_gets_psycopg_driver() -> None:
    settings = Settings(DATABASE_URL=PLAIN, DATABASE_SYNC_URL=PLAIN)
    assert settings.DATABASE_SYNC_URL.startswith("postgresql+psycopg://")


def test_explicit_driver_urls_are_untouched() -> None:
    url = "postgresql+asyncpg://chronomate:strong-password-123@db:5432/chronomate"
    assert Settings(DATABASE_URL=url).DATABASE_URL == url
    sqlite = "sqlite+aiosqlite:///./test.db"
    assert Settings(DATABASE_URL=sqlite).DATABASE_URL == sqlite


def test_polling_is_refused_while_webhook_is_configured() -> None:
    settings = Settings(TELEGRAM_WEBHOOK_URL="https://api.example.com/api/v1/bot/webhook")
    with pytest.raises(RuntimeError, match="TELEGRAM_WEBHOOK_URL"):
        ensure_polling_allowed(settings)


def test_polling_is_allowed_without_webhook() -> None:
    ensure_polling_allowed(Settings(TELEGRAM_WEBHOOK_URL=""))


class _FakeBot:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def set_webhook(self, **kwargs) -> bool:
        self.calls.append(kwargs)
        return True


async def test_register_webhook_sends_url_secret_and_update_types() -> None:
    bot = _FakeBot()
    settings = Settings(
        TELEGRAM_WEBHOOK_URL="https://api.example.com/api/v1/bot/webhook",
        TELEGRAM_WEBHOOK_SECRET="webhook-secret_0123456789",
    )
    await register_webhook(bot, settings, allowed_updates=["message", "callback_query"])
    assert bot.calls == [
        {
            "url": "https://api.example.com/api/v1/bot/webhook",
            "secret_token": "webhook-secret_0123456789",
            "allowed_updates": ["message", "callback_query"],
            "drop_pending_updates": False,
        }
    ]


async def test_register_webhook_is_a_noop_without_url() -> None:
    bot = _FakeBot()
    await register_webhook(bot, Settings(TELEGRAM_WEBHOOK_URL=""), allowed_updates=[])
    assert bot.calls == []

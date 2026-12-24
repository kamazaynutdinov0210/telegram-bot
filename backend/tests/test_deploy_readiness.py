"""Deployment-readiness regression tests."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import pytest

import app.bot.dispatcher as bot_dispatcher
import app.bot.handlers as bot_handlers
import app.bot.setup as bot_setup
from app.bot.setup import ensure_polling_allowed, register_webhook
from app.core.config import Settings, is_public_webhook_url
from app.main import create_app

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


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.com/api/v1/bot/webhook",
        "https://chronomate-api.onrender.com/api/v1/bot/webhook",
        "  https://api.example.com/hook  ",
        "https://8.8.8.8/hook",
        "https://API.EXAMPLE.COM:8443/hook",
    ],
)
def test_public_https_urls_are_accepted(url: str) -> None:
    assert is_public_webhook_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "http://api.example.com/hook",
        "ftp://api.example.com/hook",
        "api.example.com/hook",
        "https:///hook",
        "https://localhost/hook",
        "https://LOCALHOST:8000/hook",
        "https://127.0.0.1/hook",
        "https://127.0.0.2/hook",
        "https://[::1]/hook",
        "https://10.0.0.5/hook",
        "https://172.16.3.4/hook",
        "https://192.168.1.10:8000/hook",
        "https://169.254.1.1/hook",
        "https://0.0.0.0/hook",
        "https://[fd00::1]/hook",
        "https://[fe80::1]/hook",
    ],
)
def test_non_public_urls_are_rejected(url: str) -> None:
    assert is_public_webhook_url(url) is False


def test_is_public_webhook_url_handles_none() -> None:
    assert is_public_webhook_url(None) is False  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/api/v1/bot/webhook",
        "https://127.0.0.1/api/v1/bot/webhook",
        "https://192.168.1.10/api/v1/bot/webhook",
    ],
)
def test_polling_is_allowed_with_non_public_webhook_url(
    url: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="chronomate"):
        ensure_polling_allowed(Settings(TELEGRAM_WEBHOOK_URL=url))
    assert "not a public HTTPS URL; using polling instead" in caplog.text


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


# --- API lifespan: webhook startup ------------------------------------------

VALID_TOKEN = "123456789:" + "A" * 35  # format-valid, not a real token


class _StartupRecorder:
    """Replaces the bot pieces the API lifespan imports, so no network is used."""

    def __init__(self, fail_with: Exception | None = None) -> None:
        self.fail_with = fail_with
        self.bots_created = 0
        self.menu_calls = 0
        self.webhook_calls = 0

    def create_bot(self):
        recorder = self

        @asynccontextmanager
        async def _cm():
            recorder.bots_created += 1
            yield object()

        return _cm()

    async def configure_bot_menu(self, bot, settings) -> None:
        self.menu_calls += 1
        if self.fail_with is not None:
            raise self.fail_with

    async def register_webhook(self, bot, settings, allowed_updates) -> None:
        self.webhook_calls += 1


def _install(monkeypatch: pytest.MonkeyPatch, recorder: _StartupRecorder) -> None:
    monkeypatch.setattr(bot_dispatcher, "create_bot", recorder.create_bot)
    monkeypatch.setattr(bot_handlers, "register_routers", lambda dp: None)
    monkeypatch.setattr(bot_setup, "configure_bot_menu", recorder.configure_bot_menu)
    monkeypatch.setattr(bot_setup, "register_webhook", recorder.register_webhook)


async def _run_lifespan(settings: Settings) -> None:
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        pass


def _settings(base: Settings, webhook_url: str, token: str = VALID_TOKEN) -> Settings:
    return base.model_copy(
        update={"TELEGRAM_WEBHOOK_URL": webhook_url, "TELEGRAM_BOT_TOKEN": token}
    )


async def test_lifespan_registers_public_webhook(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    recorder = _StartupRecorder()
    _install(monkeypatch, recorder)
    with caplog.at_level(logging.INFO, logger="chronomate"):
        await _run_lifespan(_settings(test_settings, "https://api.example.com/api/v1/bot/webhook"))
    assert (recorder.menu_calls, recorder.webhook_calls) == (1, 1)
    assert "Telegram webhook registered" in caplog.text


@pytest.mark.parametrize(
    "url",
    ["http://localhost:8000/api/v1/bot/webhook", "https://192.168.1.10/api/v1/bot/webhook"],
)
async def test_lifespan_skips_non_public_webhook(
    url: str,
    test_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    recorder = _StartupRecorder()
    _install(monkeypatch, recorder)
    with caplog.at_level(logging.WARNING, logger="chronomate"):
        await _run_lifespan(_settings(test_settings, url))
    assert (recorder.menu_calls, recorder.webhook_calls) == (0, 0)
    assert "skipping webhook registration" in caplog.text


async def test_lifespan_survives_telegram_setup_failure(
    test_settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    recorder = _StartupRecorder(fail_with=RuntimeError("telegram unreachable"))
    _install(monkeypatch, recorder)
    with caplog.at_level(logging.ERROR, logger="chronomate"):
        # Must not raise: the REST API stays up when Telegram setup fails.
        await _run_lifespan(_settings(test_settings, "https://api.example.com/api/v1/bot/webhook"))
    assert recorder.menu_calls == 1
    assert recorder.webhook_calls == 0
    assert "Telegram webhook setup failed" in caplog.text


@pytest.mark.parametrize(("url", "token"), [("", VALID_TOKEN), ("   ", VALID_TOKEN)])
async def test_lifespan_does_nothing_without_webhook_url(
    url: str, token: str, test_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder = _StartupRecorder()
    _install(monkeypatch, recorder)
    await _run_lifespan(_settings(test_settings, url, token))
    assert recorder.bots_created == 0

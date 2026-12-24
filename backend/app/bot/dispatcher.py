"""Telegram bot dispatcher and bot instance factory.

ChronoMate supports two run modes:

* **Polling** (default for development) — the bot polls Telegram for updates.
* **Webhook** (production) — FastAPI receives webhook updates and feeds them to
  the same dispatcher via ``dp.feed_update``.

The :data:`bot` and :data:`dp` singletons are initialized lazily (PEP 562
``__getattr__``) so the package imports cleanly even when
``TELEGRAM_BOT_TOKEN`` is not configured (e.g. API-only runs or tests).
"""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.core.config import get_settings

_settings = get_settings()

_bot: Bot | None = None
_dp: Dispatcher | None = None


def build_storage():
    """Build FSM storage: Redis when configured and available, otherwise in-memory.

    The redis dependency is imported lazily so the bot can run in polling mode
    without the optional redis package installed. Falls back to memory storage
    if Redis is configured but the package is missing.
    """
    if _settings.REDIS_URL:
        try:
            from aiogram.fsm.storage.redis import RedisStorage

            return RedisStorage.from_url(_settings.REDIS_URL)
        except ImportError:  # pragma: no cover - redis optional in dev
            import logging

            logging.getLogger("chronomate.bot").warning(
                "REDIS_URL is set but the 'redis' package is not installed; "
                "falling back to in-memory FSM storage."
            )
    return MemoryStorage()


def create_bot() -> Bot:
    """Create the aiogram Bot instance with HTML parse mode.

    Token validity is not enforced here so the package imports cleanly without a
    configured token (e.g. API-only runs or tests). The polling entrypoint and
    webhook startup validate the token before any network call is made. When no
    usable token is configured, a placeholder is used; any real API call then
    fails with a clear Telegram error rather than at import time.
    """
    token = _settings.TELEGRAM_BOT_TOKEN
    if not token or ":" not in token:
        token = "0:placeholder"
    return Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    """Create the aiogram Dispatcher with FSM storage + callback de-duplication."""
    from app.bot.middleware import DeduplicateCallbackMiddleware

    dispatcher = Dispatcher(storage=build_storage())
    dispatcher.callback_query.middleware(DeduplicateCallbackMiddleware())
    return dispatcher


async def close_bot() -> None:
    """Close the shared bot's HTTP session if it was ever created."""
    global _bot
    if _bot is not None:
        await _bot.session.close()
        _bot = None


def __getattr__(name: str):
    """Lazy module-level singletons for ``bot`` and ``dp``."""
    global _bot, _dp
    if name == "bot":
        if _bot is None:
            _bot = create_bot()
        return _bot
    if name == "dp":
        if _dp is None:
            _dp = create_dispatcher()
        return _dp
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["create_bot", "create_dispatcher", "build_storage", "close_bot"]

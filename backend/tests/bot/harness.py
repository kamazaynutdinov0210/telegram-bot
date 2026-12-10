"""Test harness for ChronoMate Telegram bot handlers.

Builds a real Dispatcher via ``create_dispatcher()``, imports all handler
modules (exactly as ``polling.py`` does), and feeds real ``Update`` objects
through ``dp.feed_update(bot, update)``.  A fake Bot session records every
API call (sendMessage, editMessageText, editMessageCaption,
answerCallbackQuery, sendPhoto) so tests can assert what the user would see.

Usage::

    harness = await DispatcherHarness.create()
    await harness.send_text(123, "/start")
    reply = harness.last_text()
    assert "Welcome" in reply
    await harness.close()
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.methods import TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    Message,
    PhotoSize,
    Update,
    User,
)
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bot.dispatcher import dp  # global singleton
from app.core.config import Settings
from app.db.base import Base

TEST_BOT_TOKEN = "123456789:ABCdefGHIjklMNOpqrSTUvwxYZ"


class FakeSession:
    """Fake Telegram session that records every API call instead of sending
    to the network."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def __call__(
        self,
        bot: Bot,
        method: TelegramMethod,
        timeout: int | None = None,
    ) -> Any:
        payload: dict[str, Any] = {}
        if hasattr(method, "model_dump"):
            try:
                payload = method.model_dump(exclude_unset=True)
            except Exception:  # pragma: no cover - defensive
                payload = {"method": method.__class__.__name__}
        else:
            payload = {"method": method.__class__.__name__}
        self.calls.append(payload)
        return self._fake_result(method)

    def _fake_result(self, method: TelegramMethod) -> Any:
        name = type(method).__name__
        if name == "SendMessage":
            return Message(
                message_id=len(self.calls),
                date=int(time.time()),
                chat=Chat(id=1, type="private"),
                from_user=User(id=1, is_bot=False, first_name="Bot"),
            )
        if name == "SendPhoto":
            return Message(
                message_id=len(self.calls),
                date=int(time.time()),
                chat=Chat(id=1, type="private"),
                from_user=User(id=1, is_bot=False, first_name="Bot"),
            )
        # AnswerCallbackQuery, EditMessageText, etc. -> True
        return True


class FakeBot(Bot):
    """Bot that records API calls instead of sending to Telegram."""

    def __init__(self, token: str = TEST_BOT_TOKEN) -> None:
        super().__init__(
            token=token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        self.session = FakeSession()

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.session.calls

    def last_reply(self) -> dict[str, Any] | None:
        if not self.calls:
            return None
        return self.calls[-1]

    def last_text(self) -> str | None:
        call = self.last_reply()
        if call is None:
            return None
        return call.get("text")

    def all_texts(self) -> list[str]:
        return [c.get("text", "") for c in self.calls if "text" in c]

    def clear(self) -> None:
        self.calls.clear()


@dataclass
class DispatcherHarness:
    """Holds the global Dispatcher (populated by handler imports), fake Bot,
    and test DB session factory.

    Handler modules call ``dp.include_router(router)`` at import time on the
    global ``dp`` singleton from ``app.bot.dispatcher`` — exactly as
    ``polling.py`` does.  So we import handlers (which populates the global
    ``dp``) and then feed updates through that same ``dp``.
    """

    bot: FakeBot
    dp: Dispatcher

    @classmethod
    async def create(cls, settings: Settings | None = None) -> DispatcherHarness:
        if settings is None:
            settings = Settings(
                APP_ENV="test",
                TELEGRAM_BOT_TOKEN=TEST_BOT_TOKEN,
                DATABASE_URL="sqlite+aiosqlite:///:memory:",
                DATABASE_SYNC_URL="sqlite:///:memory:",
                RATE_LIMIT_ENABLED=False,
                # Force in-memory FSM storage in tests: the global dispatcher
                # singleton is built from get_settings(), whose REDIS_URL
                # default points at localhost — a fresh clone/CI has no Redis
                # there and feed_update() would try to connect.
                REDIS_URL="",
                FILE_STORAGE_ROOT="/tmp/chronomate_test_uploads",
            )

        # ------------------------------------------------------------------
        # Patch AsyncSessionLocal so all handlers use the test SQLite DB.
        # Handlers import ``AsyncSessionLocal`` from ``app.db.session`` at
        # module level, so we patch both the module and every handler module
        # that imported it.
        # ------------------------------------------------------------------
        import app.db.session as db_session_module

        engine = create_async_engine(settings.DATABASE_URL, echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

        # Patch the source module.
        db_session_module.AsyncSessionLocal = session_factory  # type: ignore[assignment]

        # Patch every handler module that did `from app.db.session import
        # AsyncSessionLocal` so they also use the test DB.
        for mod_name, mod in list(sys.modules.items()):
            if mod_name.startswith("app.bot.handlers") and hasattr(mod, "AsyncSessionLocal"):
                mod.AsyncSessionLocal = session_factory  # type: ignore[assignment]

        bot = FakeBot(settings.TELEGRAM_BOT_TOKEN)
        # Use the global dp singleton that handler modules register on at
        # import time (same as polling.py).
        dispatcher = dp

        # Import handlers exactly as polling.py does — this registers all
        # routers on the global dispatcher via register_routers(dp).
        from app.bot import handlers  # noqa: F401
        from app.bot.handlers import register_routers  # type: ignore[import-found]

        # Guard: only register routers once across fixture re-uses.
        # aiogram routers cannot be included twice on the same dispatcher.
        if not getattr(dispatcher, "_chronomate_routers_registered", False):
            register_routers(dispatcher)
            dispatcher._chronomate_routers_registered = True

        return cls(bot=bot, dp=dispatcher)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def send_text(self, user_id: int, text: str, message_id: int = 1) -> None:
        """Feed a text message Update as if sent by ``user_id``."""
        update = Update(
            update_id=abs(uuid4().int) % (10**9),
            message=Message(
                message_id=message_id,
                date=int(time.time()),
                chat=Chat(id=user_id, type="private"),
                from_user=User(id=user_id, is_bot=False, first_name="User"),
                text=text,
            ),
        )
        await self.dp.feed_update(self.bot, update)

    async def press(
        self, user_id: int, callback_data: str, message_id: int = 1
    ) -> None:
        """Feed a callback_query Update as if the user pressed a button."""
        update = Update(
            update_id=abs(uuid4().int) % (10**9),
            callback_query=CallbackQuery(
                id=f"cb_{user_id}_{message_id}",
                from_user=User(id=user_id, is_bot=False, first_name="User"),
                chat_instance=str(user_id),
                message=Message(
                    message_id=message_id,
                    date=int(time.time()),
                    chat=Chat(id=user_id, type="private"),
                    from_user=User(id=1, is_bot=True, first_name="Bot"),
                ),
                data=callback_data,
            ),
        )
        await self.dp.feed_update(self.bot, update)

    async def press_on_photo(
        self, user_id: int, callback_data: str, message_id: int = 1
    ) -> None:
        """Feed a callback_query on a photo message (tests edit_text on photo)."""
        update = Update(
            update_id=abs(uuid4().int) % (10**9),
            callback_query=CallbackQuery(
                id=f"cb_{user_id}_{message_id}",
                from_user=User(id=user_id, is_bot=False, first_name="User"),
                chat_instance=str(user_id),
                message=Message(
                    message_id=message_id,
                    date=int(time.time()),
                    chat=Chat(id=user_id, type="private"),
                    from_user=User(id=1, is_bot=True, first_name="Bot"),
                    photo=[
                        PhotoSize(file_id="fake", width=1, height=1, file_size=1)
                    ],
                ),
                data=callback_data,
            ),
        )
        await self.dp.feed_update(self.bot, update)

    def last_reply(self) -> dict[str, Any] | None:
        return self.bot.last_reply()

    def last_text(self) -> str | None:
        return self.bot.last_text()

    def all_texts(self) -> list[str]:
        return self.bot.all_texts()

    def clear_calls(self) -> None:
        self.bot.clear()

    async def close(self) -> None:
        pass

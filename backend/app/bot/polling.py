"""Long-polling entrypoint for the ChronoMate Telegram bot.

Run with:

    python -m app.bot.polling

Requires TELEGRAM_BOT_TOKEN in the environment/.env.
"""

from __future__ import annotations

import asyncio
import logging

from app.bot.dispatcher import bot, dp
from app.bot.handlers import register_routers
from app.bot.setup import configure_bot_menu
from app.core.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("chronomate.bot")

settings = get_settings()

# Register handlers: feature routers first, catch-all guard last.
register_routers(dp)


async def on_startup() -> None:
    opened_app = await configure_bot_menu(bot, settings)
    if opened_app:
        logger.info("Chat menu button configured to open the Mini App.")
    else:
        logger.info("Chat menu button set to commands (no HTTPS Mini App URL).")
    logger.info("ChronoMate bot started (polling).")


async def on_shutdown() -> None:
    await bot.session.close()
    logger.info("ChronoMate bot stopped.")


async def main() -> None:
    settings.validate_runtime()
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not set. Check your .env file.")
        return
    await on_startup()
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await on_shutdown()


if __name__ == "__main__":
    asyncio.run(main())

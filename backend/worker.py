"""Entrypoint for the ChronoMate persistent reminder worker.

Run with:

    python worker.py

Requires DATABASE_URL and TELEGRAM_BOT_TOKEN in the environment/.env.
"""

from __future__ import annotations

import asyncio
import logging
import signal

from app.core.config import get_settings
from app.worker.reminder_worker import ReminderWorker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("chronomate.worker")


async def main() -> None:
    settings = get_settings()
    settings.validate_runtime()
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not set; worker cannot send reminders.")
        return

    worker = ReminderWorker(settings=settings)

    loop = asyncio.get_running_loop()
    stop_requested = asyncio.Event()

    def _handle_signal() -> None:
        logger.info("Shutdown signal received.")
        stop_requested.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handle_signal)
        except NotImplementedError:  # pragma: no cover - Windows
            pass

    run_task = asyncio.create_task(worker.run())
    await stop_requested.wait()
    worker.stop()
    await run_task


if __name__ == "__main__":
    asyncio.run(main())

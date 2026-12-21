"""Shared bot setup: commands and the in-Telegram Mini App menu button."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from aiogram import Bot, types

from app.core.config import Settings, is_public_webhook_url

BOT_COMMANDS = [
    types.BotCommand(command="start", description="Welcome & main menu"),
    types.BotCommand(command="menu", description="Open workspace menu"),
    types.BotCommand(command="help", description="Usage guide"),
    types.BotCommand(command="app", description="Open the Mini App in Telegram"),
    types.BotCommand(command="today", description="Today's schedule"),
    types.BotCommand(command="date", description="Open a date (YYYY-MM-DD)"),
    types.BotCommand(command="new", description="Quick-add via natural language"),
    types.BotCommand(command="items", description="Upcoming items"),
    types.BotCommand(command="deadlines", description="Deadline check"),
    types.BotCommand(command="focus", description="Start a focus session"),
    types.BotCommand(command="search", description="Search items and files"),
    types.BotCommand(command="backup", description="Export your data"),
    types.BotCommand(command="plan", description="Suggest today's schedule"),
    types.BotCommand(command="courses", description="List your courses"),
    types.BotCommand(command="habits", description="Today's habits"),
    types.BotCommand(command="review", description="Weekly review"),
    types.BotCommand(command="insights", description="Weekly insights"),
    types.BotCommand(command="settings", description="Timezone & Google Calendar"),
]


async def configure_bot_menu(bot: Bot, settings: Settings) -> bool:
    """Register commands and set the chat menu button.

    Returns True when the Mini App menu button was configured (HTTPS URL set).
    """
    await bot.set_my_commands(BOT_COMMANDS, scope=types.BotCommandScopeDefault())
    url = (settings.TELEGRAM_MINI_APP_URL or "").strip()
    if url.startswith("https://"):
        await bot.set_chat_menu_button(
            menu_button=types.MenuButtonWebApp(
                text="Open ChronoMate",
                web_app=types.WebAppInfo(url=url),
            ),
        )
        return True
    await bot.set_chat_menu_button(menu_button=types.MenuButtonCommands(type="commands"))
    return False


def ensure_polling_allowed(settings: Settings) -> None:
    """Refuse long polling when webhook mode is configured for the same token.

    Telegram delivers updates either by webhook or by getUpdates, never both.
    Running the polling process next to a webhook deployment would delete or
    fight the webhook, so fail fast with an actionable message instead.
    """
    if (settings.TELEGRAM_WEBHOOK_URL or "").strip():
        webhook_url = settings.TELEGRAM_WEBHOOK_URL.strip()
        if is_public_webhook_url(webhook_url):
            raise RuntimeError(
                "TELEGRAM_WEBHOOK_URL is set to a public HTTPS webhook, so this bot "
                "runs in webhook mode inside the API. Do not start the polling "
                "process; unset TELEGRAM_WEBHOOK_URL to use polling."
            )
        logging.getLogger("chronomate").warning(
            "TELEGRAM_WEBHOOK_URL is not a public HTTPS URL; using polling instead."
        )


async def register_webhook(
    bot: Bot, settings: Settings, allowed_updates: Sequence[str]
) -> bool:
    """Point Telegram at the API's webhook endpoint (idempotent).

    Returns False when webhook mode is not configured.
    """
    url = (settings.TELEGRAM_WEBHOOK_URL or "").strip()
    if not url:
        return False
    await bot.set_webhook(
        url=url,
        secret_token=settings.TELEGRAM_WEBHOOK_SECRET or None,
        allowed_updates=list(allowed_updates),
        drop_pending_updates=False,
    )
    return True

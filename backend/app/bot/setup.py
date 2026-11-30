"""Shared bot setup: commands and the in-Telegram Mini App menu button."""

from __future__ import annotations

from aiogram import Bot, types

from app.core.config import Settings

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

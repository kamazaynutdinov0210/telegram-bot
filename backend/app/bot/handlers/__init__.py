"""Importing this package registers every aiogram router with the dispatcher.

The polling entrypoint imports ``app.bot.handlers`` so all handlers are loaded.
"""

# Catch-all callback guard must be included LAST.
from app.bot.handlers import (
    academic,
    backup,
    callback_guard,  # noqa: E402
    callbacks,
    capture,
    commands,
    deadlines,
    files,
    focus,
    habits,
    hubs,
    insights,
    menu,
    planner,
    review,
    search,
)

__all__ = [
    "academic",
    "backup",
    "callbacks",
    "capture",
    "commands",
    "deadlines",
    "files",
    "focus",
    "habits",
    "hubs",
    "insights",
    "menu",
    "planner",
    "review",
    "search",
    "callback_guard",
]

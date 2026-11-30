"""Importing this package registers every aiogram router with the dispatcher.

The polling entrypoint imports ``app.bot.handlers`` so all handlers are loaded.
"""

from app.bot.handlers import (
    academic,
    backup,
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
    "callbacks", "capture", "commands", "deadlines", "files", "focus", "habits",
    "hubs", "insights", "menu",
    "planner", "review", "search",
]

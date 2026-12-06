"""Handler registration for ChronoMate Telegram bot.

Feature routers are imported here (their ``@router`` decorators collect
handlers at import time) and then included on the Dispatcher in the correct
order via :func:`register_routers`.  The catch-all
:class:`app.bot.handlers.callback_guard.router` is always included LAST so it
only sees callbacks no feature router handled.
"""

from __future__ import annotations

from aiogram import Dispatcher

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
from app.bot.handlers.callback_guard import router as callback_guard_router

# Feature routers in the order they should be registered (before the guard).
_FEATURE_ROUTERS = (
    academic.router,
    backup.router,
    callbacks.router,
    capture.router,
    commands.router,
    deadlines.router,
    files.router,
    focus.router,
    habits.router,
    hubs.router,
    insights.router,
    menu.router,
    planner.router,
    review.router,
    search.router,
)


def register_routers(dispatcher: Dispatcher) -> None:
    """Include all feature routers on the dispatcher, then the catch-all
    callback guard last.

    Calling this replaces the previous pattern of each handler module calling
    ``dp.include_router(router)`` at import time, which registered the
    catch-all guard first (because ``callback_guard`` was imported third in
    this package) and shadowed every feature handler.
    """
    for router in _FEATURE_ROUTERS:
        dispatcher.include_router(router)
    dispatcher.include_router(callback_guard_router)


__all__ = [
    "register_routers",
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

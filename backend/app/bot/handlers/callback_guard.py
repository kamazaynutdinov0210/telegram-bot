"""Catch-all callback guard + duplicate-callback protection.

* Unknown / malformed callback data is answered safely (never a dead button,
  never an unhandled error).
* Every callback is answered exactly once (stale/duplicate presses are
  tolerated).

Duplicate *processing* is prevented by
:class:`app.bot.middleware.DeduplicateCallbackMiddleware`, registered on the
dispatcher. This router must be included LAST so it only sees callbacks no
other router handled.
"""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import CallbackQuery

from app.bot.dispatcher import dp

router = Router()
logger = logging.getLogger("chronomate.bot.callbacks")

# Callback data is short, opaque and validated; Telegram caps it at 64 bytes.
MAX_CALLBACK_DATA = 64


def is_valid_callback_data(data: str | None) -> bool:
    """A callback is safe only if it's short, non-empty, printable text."""
    if not data:
        return False
    if len(data.encode("utf-8")) > MAX_CALLBACK_DATA:
        return False
    # Reject control characters / whitespace-only payloads.
    if any(ord(ch) < 32 for ch in data):
        return False
    return bool(data.strip())


@router.callback_query()
async def on_unknown_callback(callback: CallbackQuery) -> None:
    """Fallback for unknown or malformed callbacks — answered safely."""
    data = callback.data
    logger.info(
        "Unknown callback data=%r user=%s",
        data,
        callback.from_user.id if callback.from_user else None,
    )
    try:
        if not is_valid_callback_data(data):
            await callback.answer("❗ This action isn't available anymore.", show_alert=True)
        else:
            await callback.answer(
                "❗ Unknown action. Return to the menu and try again.", show_alert=True
            )
    except Exception:  # noqa: BLE001 - never propagate to the user
        logger.exception("Failed to answer unknown callback.")


dp.include_router(router)

__all__ = ["router", "is_valid_callback_data", "on_unknown_callback", "MAX_CALLBACK_DATA"]

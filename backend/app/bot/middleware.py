"""aiogram middleware for ChronoMate.

``DeduplicateCallbackMiddleware`` prevents duplicate callback processing when
Telegram delivers the same callback query more than once (double-tap, retry,
re-delivery). It keys on Telegram's unique ``callback_query.id`` and keeps a
bounded, per-process record. Combined with persistent FSM storage and
per-user DB state, user data stays intact and users are isolated.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, TelegramObject

# Remember this many recent callback ids per process.
_MAX_TRACKED = 2048


class DeduplicateCallbackMiddleware(BaseMiddleware):
    """Drop already-seen callback queries so actions run at most once."""

    def __init__(self, max_tracked: int = _MAX_TRACKED) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._max_tracked = max_tracked

    async def __call__(
        self,
        handler,
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, CallbackQuery):
            callback_id = event.id
            if callback_id:
                if callback_id in self._seen:
                    # Already processed: still answer so the button stops spinning.
                    try:
                        await event.answer()
                    except Exception:  # noqa: BLE001 - already answered / stale
                        pass
                    return None
                self._seen[callback_id] = None
                self._seen.move_to_end(callback_id)
                while len(self._seen) > self._max_tracked:
                    self._seen.popitem(last=False)
        return await handler(event, data)


__all__ = ["DeduplicateCallbackMiddleware"]

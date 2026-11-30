"""Telegram Bot webhook endpoint (production mode).

In production the bot runs behind this FastAPI webhook instead of long polling.
Telegram POSTs updates here; they are fed into the same aiogram dispatcher used
by the polling entrypoint.
"""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Request, status

import app.bot.handlers  # noqa: F401 - registers all routers with dp
from app.bot.dispatcher import bot, dp

router = APIRouter(prefix="/bot", tags=["bot"])


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, str]:
    """Receive Telegram webhook updates and dispatch to aiogram handlers."""
    # Optional secret token validation (set via setWebhook secret_token).
    # Enforce when TELEGRAM_WEBHOOK_SECRET is configured.
    from app.core.config import get_settings

    settings = get_settings()
    expected_secret = getattr(settings, "TELEGRAM_WEBHOOK_SECRET", "") or ""
    if expected_secret and x_telegram_bot_api_secret_token != expected_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid secret token.",
        )

    update = await request.json()
    await dp.feed_update(bot, update)
    return {"status": "ok"}

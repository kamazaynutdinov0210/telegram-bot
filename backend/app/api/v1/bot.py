"""Telegram Bot webhook endpoint (production mode).

In production the bot runs behind this FastAPI webhook instead of long polling.
Telegram POSTs updates here; they are fed into the same aiogram dispatcher used
by the polling entrypoint.
"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

import app.bot.handlers  # noqa: F401 - registers all routers with dp
from app.bot.dispatcher import bot, dp
from app.core.config import Settings, get_settings

router = APIRouter(prefix="/bot", tags=["bot"])


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Receive Telegram webhook updates and dispatch to aiogram handlers."""
    expected_secret = settings.TELEGRAM_WEBHOOK_SECRET or ""
    if not expected_secret:
        # Fail closed in production; allow secret-less operation in local dev.
        if settings.APP_ENV.lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Webhook secret is not configured.",
            )
    elif not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        x_telegram_bot_api_secret_token, expected_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid secret token.",
        )

    update = await request.json()
    await dp.feed_update(bot, update)
    return {"status": "ok"}

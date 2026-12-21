import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.middleware import (
    RateLimiter,
    RequestContextMiddleware,
    install_error_handlers,
)
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings, is_public_webhook_url

logger = logging.getLogger("chronomate")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.validate_runtime()
    limiter = RateLimiter(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Webhook mode: register commands and the in-Telegram Mini App menu button.
        webhook_url = (settings.TELEGRAM_WEBHOOK_URL or "").strip()
        if webhook_url and settings.TELEGRAM_BOT_TOKEN:
            from app.bot.dispatcher import create_bot, dp
            from app.bot.handlers import register_routers
            from app.bot.setup import configure_bot_menu, register_webhook

            # Register handlers: feature routers first, catch-all guard last.
            register_routers(dp)

            async with create_bot() as bot:
                if not is_public_webhook_url(webhook_url):
                    logger.warning(
                        "TELEGRAM_WEBHOOK_URL is not a public HTTPS URL; skipping "
                        "webhook registration. Run the bot in polling mode (unset "
                        "TELEGRAM_WEBHOOK_URL) or set a public HTTPS URL to receive "
                        "Telegram updates."
                    )
                else:
                    try:
                        await configure_bot_menu(bot, settings)
                        # Without setWebhook Telegram never calls /bot/webhook.
                        await register_webhook(bot, settings, dp.resolve_used_update_types())
                        logger.info(
                            "Telegram webhook registered and bot menu configured (webhook mode)."
                        )
                    except Exception:
                        # A transient Telegram API error must not take the REST
                        # API down; the webhook can be retried by redeploying.
                        logger.exception(
                            "Telegram webhook setup failed; continuing without "
                            "webhook mode. The API stays available, but Telegram "
                            "updates will not be delivered until the webhook is "
                            "reachable and configured."
                        )
        yield
        await limiter.close()
        from app.bot.dispatcher import close_bot

        await close_bot()

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        docs_url="/docs" if settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if settings.APP_ENV != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = settings

    # CORS is added first so the request-context middleware wraps it (and adds
    # request IDs / security headers to preflight responses too).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RequestContextMiddleware,
        settings=settings,
        limiter=limiter,
    )
    install_error_handlers(app)

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()

"""Telegram backup command — creates and sends a private archive."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.dispatcher import bot, dp
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.services.storage_service import PrivateFileStorage

router = Router()
settings = get_settings()


async def deliver_backup(svc, user, chat_id: int, *, status_target=None) -> str:
    """Create and send a private backup; returns the user-facing status text."""
    try:
        backup = await svc.create_backup(user)
    except Exception:  # noqa: BLE001
        return "❗ Could not create backup."
    try:
        record = await svc.get_owned_backup(user, backup.id)
        storage = PrivateFileStorage(settings.storage_root_path)
        path = storage.open_path(record.storage_key)
    except Exception:  # noqa: BLE001
        return "❗ Backup file unavailable."
    status = (
        f"📦 Backup created ({backup.details.get('items', 0)} items, "
        f"{backup.details.get('attachments', 0)} files). Sending archive…"
    )
    if status_target is not None:
        await status_target.answer(status)
    await bot.send_document(
        chat_id=chat_id,
        document=path,
        caption="Your ChronoMate backup. Keep it private — it contains your data.",
    )
    return status


@router.message(Command("backup"))
async def cmd_backup(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        await deliver_backup(svc, user, tg.id, status_target=message)


dp.include_router(router)

__all__ = ["router", "deliver_backup"]

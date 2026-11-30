"""Daily plan command using the shared scheduling engine."""

from __future__ import annotations

from html import escape

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.dispatcher import dp
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


@router.message(Command("plan"))
async def cmd_plan(message: Message) -> None:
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
        suggestion = await svc.plan_today(user)

    if not suggestion.blocks and not suggestion.unscheduled:
        await message.answer("🗓️ No pending tasks to plan right now. Add one with /new.")
        return
    lines = [
        "<b>🗓️ Daily plan suggestion</b>",
        f"Available: {suggestion.workload.available_hours}h • "
        f"Scheduled: {suggestion.workload.scheduled_hours}h",
        "",
    ]
    for block in suggestion.blocks:
        lines.append(
            f"• {escape(block.title)} — {block.start_at:%H:%M}–{block.end_at:%H:%M} "
            f"({block.duration_minutes}m)"
        )
    for item in suggestion.unscheduled:
        lines.append(f"⚠️ {escape(item.title)}: {escape(item.reason)}")
    lines.append("\nOpen the Mini App Plan tab to confirm and save this schedule.")
    await message.answer("\n".join(lines))


dp.include_router(router)

__all__ = ["router"]

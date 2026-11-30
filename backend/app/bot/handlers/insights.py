"""Descriptive insights command."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.dispatcher import dp
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


def insights_text(summary) -> str:
    """Render the shared weekly progress summary."""
    return (
        "<b>💡 This week</b>\n"
        f"• Completed tasks: {summary.completed_this_week}\n"
        f"• Focus time: {summary.focus_minutes_this_week}m\n"
        f"• Habit check-ins: {summary.habit_completions}\n"
        f"• Overdue: {summary.overdue_count}\n\n"
        "Keep going — small consistent steps add up."
    )


@router.message(Command("insights"))
async def cmd_insights(message: Message) -> None:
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
        summary = await svc.insights_summary(user)
    await message.answer(insights_text(summary))


dp.include_router(router)

__all__ = ["router", "insights_text"]

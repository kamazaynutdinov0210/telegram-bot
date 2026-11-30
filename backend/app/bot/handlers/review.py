"""Weekly review command for Telegram."""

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


def review_text(review) -> str:
    """Render the shared weekly review preview."""
    lines = [
        "<b>📊 Weekly review</b>",
        f"{review.completed_count} completed • {review.focus_minutes}m focused "
        f"• {review.habit_completions} habit check-ins",
        "",
    ]
    if review.overdue:
        lines.append("<b>Overdue:</b>")
        lines.extend(f"• {escape(item.title)}" for item in review.overdue[:5])
    if review.upcoming:
        lines.append("\n<b>Upcoming:</b>")
        lines.extend(f"• {escape(item.title)}" for item in review.upcoming[:5])
    if not review.overdue and not review.upcoming:
        lines.append("Nothing needs attention — nice work.")
    lines.append("\nUse the actions below to keep working from here.")
    return "\n".join(lines)


@router.message(Command("review"))
async def cmd_review(message: Message) -> None:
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
        review = await svc.weekly_review_preview(user)

    await message.answer(review_text(review))


dp.include_router(router)

__all__ = ["router", "review_text"]

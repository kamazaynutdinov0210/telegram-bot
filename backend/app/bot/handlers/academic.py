"""Academic overview command for Telegram."""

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


def courses_text(courses) -> str:
    """Render the shared courses summary for commands and hub callbacks."""
    if not courses:
        return "🎓 No courses yet. Add them in the Mini App Courses tab."
    lines = ["🎓 <b>Your courses</b>", ""]
    for course in courses:
        lines.append(
            f"• <b>{escape(course.name)}</b>"
            + (f" ({escape(course.code)})" if course.code else "")
            + f" — {course.item_count} items"
        )
    lines.append("\nOpen the Mini App to manage grades and coursework.")
    return "\n".join(lines)


@router.message(Command("courses"))
async def cmd_courses(message: Message) -> None:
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
        courses = await svc.list_courses(user)
    await message.answer(courses_text(courses))


dp.include_router(router)

__all__ = ["router", "courses_text"]

"""Habit command with ownership-safe check-in callbacks."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardMarkup

from app.bot.dispatcher import dp
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()
CB_CHECK = "habit:check"


def habits_text(habits) -> str:
    """Render the shared habits summary for commands and hub callbacks."""
    if not habits:
        return "🌱 No habits yet. Add one in the Mini App Habits tab."
    lines = ["🌱 <b>Today's habits</b>", ""]
    for habit in habits:
        lines.append(
            f"• {escape(habit.name)} — {habit.today_count}/{habit.target_count} "
            f"🔥{habit.streak}"
        )
    return "\n".join(lines)


def habits_keyboard(habits) -> InlineKeyboardMarkup:
    """Check-in buttons for the current user's own habits."""
    kb = InlineKeyboardBuilder()
    for habit in habits:
        kb.button(text=f"✅ {habit.name[:24]}", callback_data=f"{CB_CHECK}|{habit.id}")
    kb.button(text="🔙 Main menu", callback_data="menu:main")
    kb.adjust(1)
    return kb.as_markup()


@router.message(Command("habits"))
async def cmd_habits(message: Message) -> None:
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
        habits = await svc.list_habits(user)
    await message.answer(habits_text(habits), reply_markup=habits_keyboard(habits))


@router.callback_query(F.data.startswith(f"{CB_CHECK}|"))
async def on_check_in(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    habit_id = callback.data.split("|", 1)[1]
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        try:
            from uuid import UUID

            habit = await svc.check_in_habit(user, UUID(habit_id))
        except Exception:  # noqa: BLE001 - ownership/404
            await callback.answer("❗ Habit not found.", show_alert=True)
            return
    await callback.answer("Checked in!")
    try:
        await callback.message.edit_text(  # type: ignore[union-attr]
            f"✅ {escape(habit.name)} — {habit.today_count}/{habit.target_count} today "
            f"🔥{habit.streak}"
        )
    except Exception:  # noqa: BLE001 - stale press
        pass


dp.include_router(router)

__all__ = ["router", "CB_CHECK", "habits_text", "habits_keyboard"]

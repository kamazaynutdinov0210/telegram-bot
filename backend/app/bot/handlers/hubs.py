"""Chat-first category hubs for the ChronoMate Telegram bot.

Every button here maps to an existing bot flow: a service method, an existing
callback, or an existing FSM state. Hubs never access the database directly and
never trust identifiers supplied in callback data.
"""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.dispatcher import dp
from app.bot.formatting import category_card_text, help_text, welcome_text
from app.bot.handlers.academic import courses_text
from app.bot.handlers.backup import deliver_backup
from app.bot.handlers.capture import CAPTURE_EDIT
from app.bot.handlers.deadlines import build_deadline_report
from app.bot.handlers.habits import habits_keyboard, habits_text
from app.bot.handlers.insights import insights_text
from app.bot.handlers.review import review_text
from app.bot.handlers.search import search_text
from app.bot.keyboards import (
    CB_HUB_ACHIEVE,
    CB_HUB_ADD_ASSIGNMENT,
    CB_HUB_ADD_EVENT,
    CB_HUB_ADD_TASK,
    CB_HUB_BACKUP,
    CB_HUB_COMPLETED,
    CB_HUB_COURSES,
    CB_HUB_DEADLINES,
    CB_HUB_FOCUS,
    CB_HUB_HABITS,
    CB_HUB_HELP,
    CB_HUB_INSIGHTS,
    CB_HUB_LIBRARY,
    CB_HUB_MAIN,
    CB_HUB_PLAN,
    CB_HUB_REVIEW,
    CB_HUB_SEARCH,
    CB_HUB_SETTINGS,
    HUB_CARD_CALLBACKS,
    category_keyboard,
    home_keyboard,
    mini_app_url,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.models.calendar_item import ItemType

router = Router()
settings = get_settings()

STATE_HUB_SEARCH = "hub_search"

_ADD_TYPE_BY_CALLBACK = {
    CB_HUB_ADD_TASK: ItemType.TASK,
    CB_HUB_ADD_EVENT: ItemType.EVENT,
    CB_HUB_ADD_ASSIGNMENT: ItemType.ASSIGNMENT,
}

HANDLED_HUB_CALLBACKS = frozenset(
    {
        *HUB_CARD_CALLBACKS,
        *_ADD_TYPE_BY_CALLBACK,
        CB_HUB_DEADLINES,
        CB_HUB_COURSES,
        CB_HUB_HABITS,
        CB_HUB_INSIGHTS,
        CB_HUB_REVIEW,
        CB_HUB_COMPLETED,
        CB_HUB_SEARCH,
        CB_HUB_BACKUP,
    }
)


async def _safe_edit(callback: CallbackQuery, text: str, reply_markup=None) -> None:
    """Edit the triggering message, tolerating stale/duplicate button presses."""
    try:
        await callback.message.edit_text(text, reply_markup=reply_markup)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001 - message may be unchanged/deleted
        pass
    await callback.answer()


async def _show_card(callback: CallbackQuery, name: str) -> None:
    """Render a category card without touching user data."""
    if not callback.from_user:
        await callback.answer()
        return
    await _safe_edit(callback, category_card_text(name), category_keyboard(name))


def _user_fields(tg) -> dict[str, str | None]:
    return {
        "telegram_id": tg.id,
        "username": getattr(tg, "username", None),
        "first_name": getattr(tg, "first_name", None),
        "last_name": getattr(tg, "last_name", None),
    }


# ------------------------------------------------------------------ cards
@router.callback_query(F.data == CB_HUB_MAIN)
async def on_hub_main(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    await _safe_edit(
        callback,
        welcome_text(tg.first_name, app_configured=mini_app_url() is not None),
        home_keyboard(),
    )


@router.callback_query(F.data == CB_HUB_HELP)
async def on_hub_help(callback: CallbackQuery) -> None:
    if not callback.from_user:
        await callback.answer()
        return
    await _safe_edit(callback, help_text(), category_keyboard("help"))


@router.callback_query(F.data == CB_HUB_PLAN)
async def on_hub_plan(callback: CallbackQuery) -> None:
    await _show_card(callback, "plan")


@router.callback_query(F.data == CB_HUB_FOCUS)
async def on_hub_focus(callback: CallbackQuery) -> None:
    await _show_card(callback, "focus")


@router.callback_query(F.data == CB_HUB_ACHIEVE)
async def on_hub_achieve(callback: CallbackQuery) -> None:
    await _show_card(callback, "achieve")


@router.callback_query(F.data == CB_HUB_LIBRARY)
async def on_hub_library(callback: CallbackQuery) -> None:
    await _show_card(callback, "library")


@router.callback_query(F.data == CB_HUB_SETTINGS)
async def on_hub_settings(callback: CallbackQuery) -> None:
    await _show_card(callback, "settings")


# ------------------------------------------------------- smart capture entry
@router.callback_query(F.data.in_(tuple(_ADD_TYPE_BY_CALLBACK)))
async def on_hub_add(callback: CallbackQuery, state: FSMContext) -> None:
    """Enter the existing Smart Capture edit FSM with a chosen item type."""
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    item_type = _ADD_TYPE_BY_CALLBACK[callback.data]
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
    await state.set_state(CAPTURE_EDIT)
    await state.update_data(
        draft={"timezone": user.timezone or "UTC", "item_type": item_type.value},
        forced_item_type=item_type.value,
        file=None,
        source_reference=None,
    )
    await _safe_edit(
        callback,
        f"<b>Add {item_type.value}</b>\n\n"
        "Send the details in plain language. You'll get an editable draft "
        "before anything is created.",
        category_keyboard("plan"),
    )


# --------------------------------------------------------- data-backed hubs
@router.callback_query(F.data == CB_HUB_DEADLINES)
async def on_hub_deadlines(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        analysis = await svc.get_deadline_analysis(user)
    text, keyboard = build_deadline_report(analysis)
    await _safe_edit(callback, text, keyboard)


@router.callback_query(F.data == CB_HUB_COURSES)
async def on_hub_courses(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        courses = await svc.list_courses(user)
    await _safe_edit(callback, courses_text(courses), category_keyboard("plan"))


@router.callback_query(F.data == CB_HUB_HABITS)
async def on_hub_habits(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        habits = await svc.list_habits(user)
    await _safe_edit(callback, habits_text(habits), habits_keyboard(habits))


@router.callback_query(F.data == CB_HUB_INSIGHTS)
async def on_hub_insights(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        summary = await svc.insights_summary(user)
    await _safe_edit(callback, insights_text(summary), home_keyboard())


@router.callback_query(F.data == CB_HUB_REVIEW)
async def on_hub_review(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        review = await svc.weekly_review_preview(user)
    await _safe_edit(callback, review_text(review), category_keyboard("achieve"))


@router.callback_query(F.data == CB_HUB_COMPLETED)
async def on_hub_completed(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        summary = await svc.insights_summary(user)
    text = (
        "<b>Completed tasks</b>\n"
        f"{summary.completed_this_week} completed this week. "
        f"{summary.focus_minutes_this_week}m focused and "
        f"{summary.habit_completions} habit check-ins."
    )
    await _safe_edit(callback, text, category_keyboard("achieve"))


@router.callback_query(F.data == CB_HUB_SEARCH)
async def on_hub_search(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.from_user:
        await callback.answer()
        return
    await state.set_state(STATE_HUB_SEARCH)
    await _safe_edit(
        callback,
        "<b>Search</b>\n\nSend a few words to find your items and files.",
        category_keyboard("library"),
    )


@router.message(F.state == STATE_HUB_SEARCH, F.text & ~F.text.startswith("/"))
async def on_hub_search_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    query = message.text.strip()
    if not query:
        return
    await state.clear()
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        try:
            result = await svc.search(user, query)
        except Exception:  # noqa: BLE001 - validation error
            await message.answer(
                "❗ Search text must be at least 2 characters.",
                reply_markup=category_keyboard("library"),
            )
            return
    await message.answer(search_text(result, query), reply_markup=category_keyboard("library"))


@router.callback_query(F.data == CB_HUB_BACKUP)
async def on_hub_backup(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        status = await deliver_backup(svc, user, tg.id)
    await _safe_edit(callback, status, category_keyboard("settings"))


dp.include_router(router)

__all__ = [
    "router",
    "STATE_HUB_SEARCH",
    "HANDLED_HUB_CALLBACKS",
    "on_hub_main",
    "on_hub_help",
    "on_hub_plan",
    "on_hub_focus",
    "on_hub_achieve",
    "on_hub_library",
    "on_hub_settings",
    "on_hub_add",
    "on_hub_deadlines",
    "on_hub_courses",
    "on_hub_habits",
    "on_hub_insights",
    "on_hub_review",
    "on_hub_completed",
    "on_hub_search",
    "on_hub_backup",
]

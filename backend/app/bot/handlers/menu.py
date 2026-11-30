"""Menu, date-navigation, and settings callbacks for a chat-only bot.

These handlers make every inline button functional without the Mini App.
"""

from __future__ import annotations

from datetime import date, timedelta
from html import escape
from urllib.parse import urlencode

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.dispatcher import dp
from app.bot.formatting import category_card_text, help_text
from app.bot.keyboards import (
    CB_DATE_NEXT,
    CB_DATE_PREV,
    CB_DATE_TODAY,
    CB_MAIN_MENU,
    CB_SETTINGS,
    CB_SETTINGS_GCAL,
    CB_SETTINGS_TZ,
    category_keyboard,
    main_menu_keyboard,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.session import AsyncSessionLocal
from app.repositories.user_repo import UserRepository

router = Router()
settings = get_settings()

STATE_SETTING_TZ = "setting_timezone"


async def _get_or_create_user(svc: BotService, tg):
    return await svc.get_or_create_user(
        telegram_id=tg.id,
        username=getattr(tg, "username", None),
        first_name=getattr(tg, "first_name", None),
        last_name=getattr(tg, "last_name", None),
    )


async def _show_date(callback: CallbackQuery, target: date) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await _get_or_create_user(svc, tg)
        text, kb = await svc.get_date_detail_text(user, target)
    await callback.message.edit_text(text, reply_markup=kb)  # type: ignore[union-attr]
    await callback.answer()


# ---------------------------------------------------------------- main menu
@router.callback_query(F.data == CB_MAIN_MENU)
async def on_main_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text(  # type: ignore[union-attr]
        "🏠 <b>ChronoMate main menu</b>\n\nWhat would you like to do?",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def on_help(callback: CallbackQuery) -> None:
    await callback.message.edit_text(help_text(), reply_markup=main_menu_keyboard())  # type: ignore[union-attr]
    await callback.answer()


# ------------------------------------------------------------ date shortcuts
@router.callback_query(F.data == CB_DATE_TODAY)
async def on_today(callback: CallbackQuery) -> None:
    await _show_date(callback, date.today())


@router.callback_query(F.data.startswith(f"{CB_DATE_PREV}|"))
async def on_prev_day(callback: CallbackQuery) -> None:
    if not callback.data:
        await callback.answer()
        return
    try:
        target = date.fromisoformat(callback.data.split("|", 1)[1]) - timedelta(days=1)
    except ValueError:
        await callback.answer("❗ Invalid date.", show_alert=True)
        return
    await _show_date(callback, target)


@router.callback_query(F.data.startswith(f"{CB_DATE_NEXT}|"))
async def on_next_day(callback: CallbackQuery) -> None:
    if not callback.data:
        await callback.answer()
        return
    try:
        target = date.fromisoformat(callback.data.split("|", 1)[1]) + timedelta(days=1)
    except ValueError:
        await callback.answer("❗ Invalid date.", show_alert=True)
        return
    await _show_date(callback, target)


# --------------------------------------------------------------- quick lists
@router.callback_query(F.data == "menu:items")
async def on_items(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await _get_or_create_user(svc, tg)
        items = await svc.list_upcoming_items(user)
    if not items:
        text = "📋 No upcoming items. Use /new or the + button to add one."
    else:
        lines = ["📋 <b>Upcoming items</b>"]
        for it in items:
            when = it.due_at or it.start_at
            lines.append(
                f"• <b>{escape(it.title)}</b> ({it.item_type.value}, {it.priority.value})"
                + (f" — {when:%d %b %H:%M}" if when else "")
            )
        text = "\n".join(lines)
    await callback.message.edit_text(text, reply_markup=main_menu_keyboard())  # type: ignore[union-attr]
    await callback.answer()


@router.callback_query(F.data == "menu:files")
async def on_files(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await _get_or_create_user(svc, tg)
        files = await svc.attachments.list_all_for_user(user)
    if not files:
        text = "📎 No attached files yet. Send a document to the bot to attach it to an item."
    else:
        lines = [f"📎 <b>Your files ({len(files)})</b>"]
        for att in files[:20]:
            lines.append(f"• {escape(att.display_name)} — {att.size_bytes / 1024:.1f} KB")
        text = "\n".join(lines)
    await callback.message.edit_text(text, reply_markup=main_menu_keyboard())  # type: ignore[union-attr]
    await callback.answer()


# ------------------------------------------------------------------ settings
@router.callback_query(F.data == CB_SETTINGS)
async def on_settings(callback: CallbackQuery) -> None:
    await callback.message.edit_text(  # type: ignore[union-attr]
        category_card_text("settings"),
        reply_markup=category_keyboard("settings"),
    )
    await callback.answer()


@router.callback_query(F.data == CB_SETTINGS_TZ)
async def on_set_timezone(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(STATE_SETTING_TZ)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "🌐 Send me an IANA timezone name, e.g. <code>Asia/Singapore</code>, "
        "<code>America/New_York</code>, or <code>UTC</code>."
    )
    await callback.answer()


@router.message(F.state == STATE_SETTING_TZ)
async def on_timezone_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    tz = message.text.strip()
    try:
        ZoneInfo(tz)
    except ZoneInfoNotFoundError:
        await message.answer("❗ Unknown timezone. Try e.g. Asia/Singapore or UTC.")
        return
    async with AsyncSessionLocal() as db:
        repo = UserRepository(db)
        user = await repo.get_by_telegram_id(tg.id)
        if not user:
            await message.answer("❗ Send /start first.")
        else:
            await repo.update_timezone(user, tz)
    await state.clear()
    await message.answer(
        f"✅ Timezone set to <code>{escape(tz)}</code>.",
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data == CB_SETTINGS_GCAL)
async def on_google_connect(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        await callback.answer(
            "❗ Google Calendar is not configured on the server.",
            show_alert=True,
        )
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await _get_or_create_user(svc, tg)
        state = create_access_token(
            subject=str(user.id),
            secret_key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
            expires_minutes=10,
            extra_claims={"purpose": "google_oauth_state"},
        )
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔗 Connect Google Calendar", url=auth_url)
    kb.adjust(1)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "📅 Tap below to authorize Google Calendar, then come back to the bot.\n\n"
        "The redirect needs a public HTTPS URL (GOOGLE_REDIRECT_URI).",
        reply_markup=kb.as_markup(),
    )
    await callback.answer()


dp.include_router(router)

__all__ = ["router"]

"""Focus mode command and callbacks (optional, user-controlled sessions)."""

from __future__ import annotations

from uuid import UUID

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.dispatcher import dp
from app.bot.formatting import focus_session_text
from app.bot.keyboards import (
    CB_FOCUS_CANCEL,
    CB_FOCUS_FINISH,
    CB_FOCUS_PAUSE,
    CB_FOCUS_RESUME,
    CB_FOCUS_START,
    main_menu_keyboard,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


def _action_kb(session) -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    sid = str(session.id)
    if session.status.value == "paused":
        kb.button(text="▶️ Resume", callback_data=f"{CB_FOCUS_RESUME}|{sid}")
    else:
        kb.button(text="⏸️ Pause", callback_data=f"{CB_FOCUS_PAUSE}|{sid}")
    kb.button(text="✅ Finish", callback_data=f"{CB_FOCUS_FINISH}|{sid}")
    kb.button(text="🗑️ Cancel", callback_data=f"{CB_FOCUS_CANCEL}|{sid}")
    kb.adjust(2, 1)
    return kb


async def _show_active(target, session) -> None:
    keyboard = _action_kb(session).as_markup()
    try:
        await target.edit_text(focus_session_text(session), reply_markup=keyboard)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001 - stale/duplicate press
        pass


async def _prompt_item(target, svc: BotService, user) -> None:
    items = await svc.list_upcoming_items(user, limit=5)
    kb = InlineKeyboardBuilder()
    for item in items:
        kb.button(
            text=f"📚 {item.title[:28]}",
            callback_data=f"{CB_FOCUS_START}|{item.id}",
        )
    kb.button(text="🎯 General session", callback_data=f"{CB_FOCUS_START}|none")
    kb.button(text="🔙 Main menu", callback_data="menu:main")
    kb.adjust(1)
    try:
        await target.edit_text(  # type: ignore[union-attr]
            "🎯 <b>Start a focus session</b>\n\nChoose an item, or start a general session.",
            reply_markup=kb.as_markup(),
        )
    except Exception:  # noqa: BLE001
        pass


@router.message(F.text == "/focus")
async def cmd_focus(message: Message) -> None:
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
        active = await svc.focus_active(user)
    if active:
        await message.answer(
            focus_session_text(active),
            reply_markup=_action_kb(active).as_markup(),
        )
    else:
        async with AsyncSessionLocal() as db:
            svc = BotService(db, settings)
            user = await svc.get_or_create_user(telegram_id=tg.id)
            await _prompt_item(message, svc, user)


@router.callback_query(F.data.startswith(f"{CB_FOCUS_START}|"))
async def on_focus_start(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    raw = callback.data.split("|", 1)[1]
    item_id = None if raw == "none" else raw
    try:
        parsed = UUID(item_id) if item_id else None
    except ValueError:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        try:
            session = await svc.focus_start(user, parsed)
        except Exception as exc:  # noqa: BLE001 - 404/409
            await callback.answer(str(getattr(exc, "detail", "Could not start")), show_alert=True)
            return
    await _show_active(callback.message, session)
    await callback.answer("Focus started")


@router.callback_query(
    F.data.startswith(f"{CB_FOCUS_PAUSE}|")
    | F.data.startswith(f"{CB_FOCUS_RESUME}|")
    | F.data.startswith(f"{CB_FOCUS_FINISH}|")
    | F.data.startswith(f"{CB_FOCUS_CANCEL}|")
)
async def on_focus_action(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    action_raw, session_raw = callback.data.split("|", 1)
    action_map = {
        CB_FOCUS_PAUSE: "pause",
        CB_FOCUS_RESUME: "resume",
        CB_FOCUS_FINISH: "finish",
        CB_FOCUS_CANCEL: "cancel",
    }
    try:
        session_id = UUID(session_raw)
    except ValueError:
        await callback.answer("❗ Invalid session.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        try:
            session = await svc.focus_action(user, session_id, action_map[action_raw])
        except Exception as exc:  # noqa: BLE001 - ownership/state errors
            await callback.answer(str(getattr(exc, "detail", "Could not update")), show_alert=True)
            return
    if action_raw == CB_FOCUS_CANCEL:
        try:
            await callback.message.edit_text(  # type: ignore[union-attr]
                f"🗑️ Focus session cancelled. Time tracked: {session.elapsed_seconds // 60}m.",
                reply_markup=main_menu_keyboard(),
            )
        except Exception:  # noqa: BLE001
            pass
    else:
        await _show_active(callback.message, session)
    await callback.answer("Updated")


dp.include_router(router)

__all__ = ["router"]

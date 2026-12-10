"""Inline keyboard callback handlers for event cards and quick actions.

Callback data format: ``<action>|<uuid>`` (e.g. ``item:view|550e8400-e29b...``).
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from uuid import UUID
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.formatting import (
    item_card_text,
)
from app.bot.keyboards import (
    CB_ITEM_BACK_DATE,
    CB_ITEM_COMPLETE,
    CB_ITEM_DELETE,
    CB_ITEM_EDIT,
    CB_ITEM_FILES,
    CB_ITEM_REMINDERS,
    CB_ITEM_RESCHEDULE,
    CB_ITEM_VIEW,
    CB_ITEM_WORKSPACE,
    CB_REMINDER_CANCEL,
    CB_REMINDER_SNOOZE,
    CB_REMINDER_VIEW,
    item_card_keyboard,
    item_reminder_keyboard,
    main_menu_keyboard,
)
from app.bot.service import BotService
from app.bot.ui import safe_edit, safe_edit_message
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()

# FSM states
STATE_EDIT_ITEM = "editing_item"  # {"item_id": str} -> next text updates item
STATE_RESCHEDULE = "rescheduling_item"  # {"item_id": str} -> next text sets date/time
STATE_CONFIRM_DELETE = "confirm_delete_item"  # {"item_id": str}
STATE_SET_REMINDER = "setting_reminder"  # {"item_id": str} -> next text sets remind_at


def _parse_item_id(callback_data: str) -> UUID | None:
    try:
        return UUID(callback_data.split("|", 1)[1])
    except (IndexError, ValueError):
        return None


async def _render_item_card(
    callback: CallbackQuery,
    svc: BotService,
    user,
    item_id: UUID,
    *,
    edit_mode: bool = False,
) -> None:
    item = await svc.get_owned_item_or_none(user, item_id)
    if not item:
        await safe_edit_message(callback.message, "❗ Item not found or not yours.")
        await callback.answer()
        return

    resp = svc.calendar.to_item_response(item, user.id)
    has_pending = any(r.status.value == "pending" for r in item.reminders)
    text = item_card_text(
        title=resp.title,
        item_type=resp.item_type,
        priority=resp.priority,
        status=resp.status,
        start_at=resp.start_at,
        end_at=resp.end_at,
        due_at=resp.due_at,
        all_day=resp.all_day,
        timezone=resp.timezone,
        course_name=resp.course_name,
        location=resp.location,
        description=resp.description,
        attachment_count=len(resp.attachments),
    )
    kb = item_card_keyboard(
        item_id,
        has_attachments=len(resp.attachments) > 0,
        has_pending_reminder=has_pending,
    )
    await safe_edit_message(callback.message, text, kb)
    await callback.answer()


async def _safe_edit(callback: CallbackQuery, text: str, reply_markup=None) -> None:
    """Edit the triggering message, tolerating stale/duplicate button presses."""
    await safe_edit(callback, text, reply_markup)


# -------------------------------------------------------------- rem:snooze
@router.callback_query(F.data.startswith(f"{CB_REMINDER_SNOOZE}|"))
async def on_reminder_snooze(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        try:
            await svc.snooze_reminder(user, item_id, minutes=10)
        except Exception:  # noqa: BLE001 - ownership/404
            await callback.answer("❗ Item not found or not yours.", show_alert=True)
            return
    await _safe_edit(callback, "😴 Reminder snoozed by 10 minutes.")


# -------------------------------------------------------------- rem:cancel
@router.callback_query(F.data.startswith(f"{CB_REMINDER_CANCEL}|"))
async def on_reminder_cancel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        try:
            await svc.cancel_reminders(user, item_id)
        except Exception:  # noqa: BLE001 - ownership/404
            await callback.answer("❗ Item not found or not yours.", show_alert=True)
            return
    await _safe_edit(callback, "🔕 Reminder cancelled for this item.")


# -------------------------------------------------------------- rem:view
@router.callback_query(F.data.startswith(f"{CB_REMINDER_VIEW}|"))
async def on_reminder_view(callback: CallbackQuery, state: FSMContext) -> None:
    """“Set reminder” button (shown when the item has no pending reminder).

    Enters the set-reminder FSM: the next text message is parsed as the
    reminder date/time by ``on_set_reminder_text``.
    """
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        item = await svc.get_owned_item_or_none(user, item_id)
        if not item:
            await callback.answer("❗ Item not found or not yours.", show_alert=True)
            return
        title = item.title
    await state.set_state(STATE_SET_REMINDER)
    await state.update_data(item_id=str(item_id))
    await _safe_edit(
        callback,
        f"🔔 <b>Set reminder</b> for <b>{escape(title)}</b>\n\n"
        "Send the reminder date and time, e.g.:\n"
        "• <i>tomorrow 9am</i>\n"
        "• <i>2026-12-10 14:00</i>\n"
        "• <i>next Friday 5pm</i>\n\n"
        "Send /cancel to abort.",
        main_menu_keyboard(),
    )
    await callback.answer("Send the reminder date/time.")


# -------------------------------------------------------------- item:files
@router.callback_query(F.data.startswith(f"{CB_ITEM_FILES}|"))
async def on_item_files(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        item = await svc.get_owned_item_or_none(user, item_id)
        if not item:
            await callback.answer("❗ Item not found or not yours.", show_alert=True)
            return
        files = await svc.list_attachments_for_item(user, item_id)

    from aiogram.utils.keyboard import InlineKeyboardBuilder

    kb = InlineKeyboardBuilder()
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    for att in files[:10]:
        kb.button(
            text=f"📎 {att.display_name[:30]}",
            url=f"{base}{att.download_url}",
        )
    kb.button(text="📤 Add file", callback_data=f"item:attach|{item_id}")
    kb.button(text="🔙 Back to item", callback_data=f"item:view|{item_id}")
    kb.adjust(1, 2)
    text = f"📂 <b>Files for {escape(item.title)}</b>\n" + (
        "\n".join(f"• {escape(a.display_name)}" for a in files) if files else "No files yet."
    )
    await _safe_edit(callback, text, kb.as_markup())


# ---------------------------------------------------------------- item:view
@router.callback_query(F.data.startswith(f"{CB_ITEM_VIEW}|"))
async def on_item_view(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        await _render_item_card(callback, svc, user, item_id)


# ---------------------------------------------------------- item:workspace
@router.callback_query(F.data.startswith(f"{CB_ITEM_WORKSPACE}|"))
async def on_item_workspace(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        try:
            text = await svc.get_workspace_summary(user, item_id)
        except Exception:  # noqa: BLE001 - 404 from ownership check
            await callback.answer("❗ Workspace not available.", show_alert=True)
            return
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    kb = InlineKeyboardBuilder()
    kb.button(text="🔙 Back to item", callback_data=f"item:view|{item_id}")
    kb.adjust(1)
    await safe_edit_message(callback.message, text, kb.as_markup())
    await callback.answer()


# --------------------------------------------------------------- item:edit
@router.callback_query(F.data.startswith(f"{CB_ITEM_EDIT}|"))
async def on_item_edit(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    await state.set_state(STATE_EDIT_ITEM)
    await state.update_data(item_id=str(item_id))
    await safe_edit_message(
        callback.message,
        "✏️ <b>Edit item</b>\n\nSend updated details in plain language. "
        "I'll update the title, date/time, priority, type, or course.\n\n"
        "Examples:\n"
        "• <i>Reschedule to Monday 2pm</i>\n"
        "• <i>Change priority to urgent</i>\n"
        "• <i>Rename to CS301 Final Exam</i>",
        main_menu_keyboard(),
    )
    await callback.answer("Send your changes as a message.")


# ----------------------------------------------------------- item:reschedule
@router.callback_query(F.data.startswith(f"{CB_ITEM_RESCHEDULE}|"))
async def on_item_reschedule(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    await state.set_state(STATE_RESCHEDULE)
    await state.update_data(item_id=str(item_id))
    await safe_edit_message(
        callback.message,
        "📅 <b>Reschedule</b>\n\nSend the new date and time, e.g.:\n"
        "• <i>tomorrow 9am</i>\n"
        "• <i>2026-12-10 14:00</i>\n"
        "• <i>next Friday 5pm</i>",
    )
    await callback.answer()


# ------------------------------------------------------------- item:complete
@router.callback_query(F.data.startswith(f"{CB_ITEM_COMPLETE}|"))
async def on_item_complete(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        await svc.complete_item(user, item_id)
    await safe_edit_message(
        callback.message,
        "✅ Item marked as completed. Reminders for this item were cancelled.",
        main_menu_keyboard(),
    )
    await callback.answer("Item completed!")


# -------------------------------------------------------------- item:delete
@router.callback_query(F.data.startswith(f"{CB_ITEM_DELETE}|"))
async def on_item_delete(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    await state.set_state(STATE_CONFIRM_DELETE)
    await state.update_data(item_id=str(item_id))
    await safe_edit_message(
        callback.message,
        "🗑️ <b>Delete this item?</b>\nThis cannot be undone and attached files will be removed.\n\n"
        "Send <b>YES</b> to confirm, or anything else to cancel.",
    )
    await callback.answer()


# ----------------------------------------------------------- item:reminders
@router.callback_query(F.data.startswith(f"{CB_ITEM_REMINDERS}|"))
async def on_item_reminders(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.data:
        await callback.answer()
        return
    item_id = _parse_item_id(callback.data)
    if not item_id:
        await callback.answer("❗ Invalid item.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=callback.from_user.id,
            username=callback.from_user.username,
            first_name=callback.from_user.first_name,
            last_name=callback.from_user.last_name,
        )
        item = await svc.get_owned_item_or_none(user, item_id)
        if not item:
            await safe_edit_message(callback.message, "❗ Item not found.")
            await callback.answer()
            return
        has_pending = any(r.status.value == "pending" for r in item.reminders)
    await safe_edit_message(
        callback.message,
        "🔔 <b>Reminders</b>\n\nManage notifications for this item.",
        item_reminder_keyboard(item_id, has_pending),
    )
    await callback.answer()


# ---------------------------------------------------------- item:back:date
@router.callback_query(F.data.startswith(f"{CB_ITEM_BACK_DATE}|"))
async def on_item_back_date(callback: CallbackQuery) -> None:
    await safe_edit_message(callback.message, "🔙 Back to main menu.", main_menu_keyboard())
    await callback.answer()


# ----------------------------------------------------- free text: edit item
@router.message(F.state == STATE_EDIT_ITEM)
async def on_edit_item_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    data = await state.get_data()
    item_id = data.get("item_id")
    await state.clear()
    if not item_id:
        await message.answer("❗ Edit session expired.")
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        item = await svc.get_owned_item_or_none(user, UUID(item_id))
        if not item:
            await message.answer("❗ Item not found.")
            return
        # Parse the edit text as a partial natural-language update.
        from app.services.nlp_parser import parse_natural_language

        parsed = parse_natural_language(message.text, tz_name=user.timezone or "UTC")
        updates: dict = {}
        if parsed.item.title:
            updates["title"] = parsed.item.title
        if parsed.item.item_type:
            updates["item_type"] = parsed.item.item_type
        if parsed.item.priority:
            updates["priority"] = parsed.item.priority
        if parsed.item.start_at is not None:
            updates["start_at"] = parsed.item.start_at
        if parsed.item.end_at is not None:
            updates["end_at"] = parsed.item.end_at
        if parsed.item.due_at is not None:
            updates["due_at"] = parsed.item.due_at
        if parsed.item.all_day is not None:
            updates["all_day"] = parsed.item.all_day
        if parsed.item.timezone:
            updates["timezone"] = parsed.item.timezone
        if parsed.item.course_name:
            updates["course_name"] = parsed.item.course_name
        if parsed.item.location:
            updates["location"] = parsed.item.location
        try:
            await svc.update_item(user, UUID(item_id), **updates)
        except Exception as exc:  # noqa: BLE001
            await message.answer(f"❗ Could not update: {exc}")
            return
    await message.answer(
        f"✅ Item updated: <b>{escape(item.title)}</b>",
        reply_markup=main_menu_keyboard(),
    )


# ------------------------------------------------- free text: reschedule item
@router.message(F.state == STATE_RESCHEDULE)
async def on_reschedule_item_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    data = await state.get_data()
    item_id = data.get("item_id")
    await state.clear()
    if not item_id:
        await message.answer("❗ Reschedule session expired.")
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        item = await svc.get_owned_item_or_none(user, UUID(item_id))
        if not item:
            await message.answer("❗ Item not found.")
            return
        from app.services.nlp_parser import parse_natural_language

        parsed = parse_natural_language(message.text, tz_name=user.timezone or "UTC")
        updates: dict = {}
        if parsed.item.due_at is not None:
            updates["due_at"] = parsed.item.due_at
        elif parsed.item.start_at is not None:
            updates["start_at"] = parsed.item.start_at
            if parsed.item.end_at is not None:
                updates["end_at"] = parsed.item.end_at
            updates["all_day"] = parsed.item.all_day
        if parsed.item.timezone:
            updates["timezone"] = parsed.item.timezone
        if not updates:
            await message.answer("❗ I couldn't find a new date/time in that message.")
            return
        try:
            await svc.update_item(user, UUID(item_id), **updates)
        except Exception as exc:  # noqa: BLE001
            await message.answer(f"❗ Could not reschedule: {exc}")
            return
    await message.answer(
        f"📅 Item rescheduled: <b>{escape(item.title)}</b>",
        reply_markup=main_menu_keyboard(),
    )


# ------------------------------------------------- free text: set reminder
@router.message(F.state == STATE_SET_REMINDER)
async def on_set_reminder_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    if message.text.strip().lower() in {"/cancel", "/start", "/menu"}:
        await state.clear()
        await message.answer("🔔 Reminder setup cancelled.", reply_markup=main_menu_keyboard())
        return
    data = await state.get_data()
    item_id = data.get("item_id")
    if not item_id:
        await state.clear()
        await message.answer("❗ Reminder session expired. Use the item card again.")
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        item = await svc.get_owned_item_or_none(user, UUID(item_id))
        if not item:
            await state.clear()
            await message.answer("❗ Item not found.")
            return
        title = item.title
        from app.services.nlp_parser import parse_natural_language

        parsed = parse_natural_language(message.text, tz_name=user.timezone or "UTC")
        remind_at = parsed.item.start_at or parsed.item.due_at
        if remind_at is None:
            # Keep the FSM state so the user can retry with another phrasing.
            await message.answer(
                "❗ I couldn't find a date/time in that message. "
                "Try e.g. <i>tomorrow 9am</i> or <i>next Friday 5pm</i>."
            )
            return
        if remind_at.tzinfo is None:
            remind_at = remind_at.replace(tzinfo=ZoneInfo(user.timezone or "UTC"))
        if remind_at <= datetime.now(remind_at.tzinfo):
            await message.answer(
                "❗ That time is already past. Send a future date/time, "
                "or /cancel to abort."
            )
            return
        await svc.set_reminder(user, UUID(item_id), remind_at)
    await state.clear()
    await message.answer(
        f"🔔 Reminder set for <b>{escape(title)}</b> at "
        f"<b>{remind_at.strftime('%d %b %Y %H:%M')}</b>.",
        reply_markup=item_reminder_keyboard(item_id, has_pending=True),
    )


# --------------------------------------------------- free text: confirm delete
@router.message(F.state == STATE_CONFIRM_DELETE)
async def on_confirm_delete_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg:
        return
    data = await state.get_data()
    item_id = data.get("item_id")
    await state.clear()
    if not item_id:
        await message.answer("❗ Delete session expired.")
        return
    if message.text and message.text.strip().upper() != "YES":
        await message.answer("❌ Delete cancelled.", reply_markup=main_menu_keyboard())
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        await svc.calendar.delete_item(user, UUID(item_id))
    await message.answer("🗑️ Item deleted.", reply_markup=main_menu_keyboard())


__all__ = ["router"]

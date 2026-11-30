"""Chat-first category hubs for the ChronoMate Telegram bot.

Every button here maps to an existing bot flow: a service method, an existing
callback, or an existing FSM state. Hubs never access the database directly and
never trust identifiers supplied in callback data.
"""

from __future__ import annotations

from datetime import date

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.dispatcher import dp
from app.bot.formatting import (
    focus_session_text,
    focus_settings_text,
    help_text,
    onboarding_status_text,
    welcome_text,
)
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
    CB_HUB_CALENDAR,
    CB_HUB_COMPLETED,
    CB_HUB_COURSES,
    CB_HUB_DEADLINES,
    CB_HUB_FILES,
    CB_HUB_FOCUS,
    CB_HUB_FOCUS_HISTORY,
    CB_HUB_FOCUS_SETTINGS,
    CB_HUB_FOCUS_STATUS,
    CB_HUB_FOLDERS,
    CB_HUB_HABITS,
    CB_HUB_HELP,
    CB_HUB_INSIGHTS,
    CB_HUB_LIBRARY,
    CB_HUB_MAIN,
    CB_HUB_NOTES,
    CB_HUB_NOTIFICATIONS,
    CB_HUB_PERSONALIZATION,
    CB_HUB_PLAN,
    CB_HUB_PROFILE,
    CB_HUB_PROGRESS,
    CB_HUB_PROJECTS,
    CB_HUB_RECENT,
    CB_HUB_RECURRING,
    CB_HUB_REVIEW,
    CB_HUB_SEARCH,
    CB_HUB_SETTINGS,
    CB_HUB_SUPPORT,
    CB_HUB_UPLOAD,
    HUB_CARD_CALLBACKS,
    category_keyboard,
    home_keyboard,
    mini_app_url,
)
from app.bot.service import BotService
from app.bot.ui import show_visual_card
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
        CB_HUB_CALENDAR,
        CB_HUB_RECURRING,
        CB_HUB_FOCUS_STATUS,
        CB_HUB_FOCUS_SETTINGS,
        CB_HUB_FILES,
        CB_HUB_NOTES,
        CB_HUB_FOLDERS,
        CB_HUB_PROJECTS,
        CB_HUB_PROFILE,
        CB_HUB_NOTIFICATIONS,
        CB_HUB_SUPPORT,
        CB_HUB_RECENT,
        CB_HUB_PERSONALIZATION,
        CB_HUB_UPLOAD,
        CB_HUB_FOCUS_HISTORY,
        CB_HUB_PROGRESS,
    }
)


async def _safe_edit(callback: CallbackQuery, text: str, reply_markup=None) -> None:
    """Edit a message safely whether it's text or media; tolerate stale presses."""
    msg = callback.message
    # 1) text message
    try:
        await msg.edit_text(text, reply_markup=reply_markup)  # type: ignore[union-attr]
        await callback.answer()
        return
    except Exception:  # noqa: BLE001 - media message / changed / deleted
        pass
    # 2) media message: edit caption instead of text
    edit_caption = getattr(msg, "edit_caption", None)
    if edit_caption is not None:
        try:
            await edit_caption(text, reply_markup=reply_markup, parse_mode="HTML")
            await callback.answer()
            return
        except Exception:  # noqa: BLE001
            pass
    # 3) last resort: send a new message and clear the stale keyboard
    try:
        clear = getattr(msg, "edit_reply_markup", None)
        if clear is not None:
            try:
                await clear(reply_markup=None)
            except Exception:  # noqa: BLE001
                pass
        await msg.answer(text, reply_markup=reply_markup)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001
        pass
    await callback.answer()


async def _show_card(callback: CallbackQuery, name: str) -> None:
    """Render a premium visual category card (real image + keyboard)."""
    if not callback.from_user:
        await callback.answer()
        return
    await show_visual_card(callback, name)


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
    await show_visual_card(
        callback,
        "welcome",
        caption=welcome_text(tg.first_name, app_configured=mini_app_url() is not None),
        keyboard=home_keyboard(),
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


@router.callback_query(F.data == CB_HUB_PROGRESS)
async def on_hub_progress(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        summary = await svc.insights_summary(user)
    await _safe_edit(callback, insights_text(summary), category_keyboard("achieve"))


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


@router.callback_query(F.data == CB_HUB_BACKUP)
async def on_hub_backup(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        status_text = await deliver_backup(svc, user, tg.id)
    await _safe_edit(callback, status_text, category_keyboard("settings"))


@router.callback_query(F.data == CB_HUB_CALENDAR)
async def on_hub_calendar(callback: CallbackQuery) -> None:
    """Open the calendar: today's schedule."""
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        text, kb = await svc.get_date_detail_text(user, date.today())
    await _safe_edit(callback, text, kb)


@router.callback_query(F.data == CB_HUB_RECURRING)
async def on_hub_recurring(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        recurring = await svc.list_recurring(user)
    lines = ["🔁 <b>Recurring events</b>"]
    if not recurring:
        lines.append("No recurring events yet. Add one from the Plan workspace.")
    for item in recurring:
        lines.append(f"• {item.title}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("plan"))


@router.callback_query(F.data == CB_HUB_FOCUS_STATUS)
async def on_hub_focus_status(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        session = await svc.focus_active(user)
    if session is None:
        await _safe_edit(
            callback,
            "🎯 No focus session is currently running. Start one from the Focus category.",
            category_keyboard("focus"),
        )
        return
    await _safe_edit(callback, focus_session_text(session), category_keyboard("focus"))


@router.callback_query(F.data == CB_HUB_FOCUS_HISTORY)
async def on_hub_focus_history(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        sessions = await svc.focus_history(user)
    lines = ["📊 <b>Focus history</b>"]
    if not sessions:
        lines.append("No completed focus sessions yet. Start one with ▶️ Start Focus.")
    for session in sessions[:15]:
        started = session.started_at.strftime("%d %b %H:%M") if session.started_at else "—"
        minutes = session.elapsed_seconds // 60
        lines.append(
            f"• {started} — {minutes}m focused, {session.status.value}"
        )
    await _safe_edit(callback, "\n".join(lines), category_keyboard("focus"))


@router.callback_query(F.data == CB_HUB_FOCUS_SETTINGS)
async def on_hub_focus_settings(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        focus = svc.focus_settings(user)
    await _safe_edit(callback, focus_settings_text(focus), category_keyboard("focus"))


@router.callback_query(F.data == CB_HUB_FILES)
async def on_hub_files(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        files = await svc.attachments.list_all_for_user(user)
    lines = ["📂 <b>Your files</b>"]
    if not files:
        lines.append("No files yet. Send a document to attach it.")
    for att in files[:20]:
        lines.append(f"• {att.display_name}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("library"))


@router.callback_query(F.data == CB_HUB_NOTES)
async def on_hub_notes(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        notes = await svc.list_notes(user)
    lines = ["📝 <b>Your notes</b>"]
    if not notes:
        lines.append("No notes yet. Use Quick Create → Note.")
    for note in notes[:20]:
        lines.append(f"• {note.title}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("library"))


@router.callback_query(F.data == CB_HUB_FOLDERS)
async def on_hub_folders(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        folders = await svc.list_folders(user)
    lines = ["🗂 <b>Your folders</b>"]
    if not folders:
        lines.append("No folders yet. Create one from the Mini App Files workspace.")
    for folder in folders:
        lines.append(f"• {folder.name}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("library"))


@router.callback_query(F.data == CB_HUB_PROJECTS)
async def on_hub_projects(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        projects = await svc.list_projects(user)
    lines = ["📦 <b>Your projects</b>"]
    if not projects:
        lines.append("No projects yet. Use Quick Create → Project.")
    for project in projects:
        lines.append(f"• {project.title}")
    await _safe_edit(callback, "\n".join(lines), home_keyboard())


@router.callback_query(F.data == CB_HUB_PROFILE)
async def on_hub_profile(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
    text = (
        "👤 <b>Profile</b>\n\n"
        f"Name: {tg.first_name or tg.username or '—'}\n"
        f"Timezone: {user.timezone or 'UTC'}\n"
        f"Notifications enabled: {user.notifications_enabled}"
    )
    await _safe_edit(callback, text, category_keyboard("settings"))


@router.callback_query(F.data == CB_HUB_NOTIFICATIONS)
async def on_hub_notifications(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        notifications = await svc.list_notifications(user)
    lines = ["🔔 <b>Notifications</b>"]
    if not notifications.items:
        lines.append("No notification history yet.")
    for item in notifications.items[:20]:
        lines.append(f"• {item.item_title} — reminded {item.remind_at:%d %b %H:%M}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("settings"))


@router.callback_query(F.data == CB_HUB_PERSONALIZATION)
async def on_hub_personalization(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        status = svc.onboarding_status(user)
    await _safe_edit(callback, onboarding_status_text(status), category_keyboard("settings"))


@router.callback_query(F.data == CB_HUB_SUPPORT)
async def on_hub_support(callback: CallbackQuery) -> None:
    if not callback.from_user:
        await callback.answer()
        return
    await _safe_edit(callback, help_text(), category_keyboard("help"))


@router.callback_query(F.data == CB_HUB_UPLOAD)
async def on_hub_upload(callback: CallbackQuery) -> None:
    """Upload file: send the user into the existing secure upload flow."""
    if not callback.from_user:
        await callback.answer()
        return
    await _safe_edit(
        callback,
        "📎 <b>Upload a file</b>\n\n"
        "Send me any document or photo in this chat. You'll get an editable "
        "draft before anything is created, and you can review or attach it.",
        category_keyboard("library"),
    )


@router.callback_query(F.data == CB_HUB_RECENT)
async def on_hub_recent(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        files = await svc.attachments.list_all_for_user(user)
    lines = ["🗂 <b>Recent documents</b>"]
    if not files:
        lines.append("No recent documents yet. Send a file to attach it.")
    for att in files[:20]:
        lines.append(f"• {att.display_name}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("library"))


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
    "on_hub_calendar",
    "on_hub_recurring",
    "on_hub_focus_status",
    "on_hub_focus_settings",
    "on_hub_files",
    "on_hub_notes",
    "on_hub_folders",
    "on_hub_projects",
    "on_hub_profile",
    "on_hub_notifications",
    "on_hub_personalization",
    "on_hub_support",
    "on_hub_recent",
    "on_hub_upload",
]

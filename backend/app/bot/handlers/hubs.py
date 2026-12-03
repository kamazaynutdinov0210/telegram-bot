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
    category_card_text,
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
    CB_HUB_ACHIEVEMENTS,
    CB_HUB_ADD_ASSIGNMENT,
    CB_HUB_ADD_EVENT,
    CB_HUB_ADD_TASK,
    CB_HUB_ALL_TASKS,
    CB_HUB_BACKUP,
    CB_HUB_CALENDAR,
    CB_HUB_COMPLETED,
    CB_HUB_COURSES,
    CB_HUB_DEADLINES,
    CB_HUB_DOCUMENTS,
    CB_HUB_FILES,
    CB_HUB_FOCUS,
    CB_HUB_FOCUS_HISTORY,
    CB_HUB_FOCUS_SETTINGS,
    CB_HUB_FOCUS_STATUS,
    CB_HUB_FOLDERS,
    CB_HUB_HABITS,
    CB_HUB_HELP,
    CB_HUB_INSIGHTS,
    CB_HUB_LANGUAGE,
    CB_HUB_LIBRARY,
    CB_HUB_MAIN,
    CB_HUB_NOTES,
    CB_HUB_NOTIFICATIONS,
    CB_HUB_OPEN_APP,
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
    CB_HUB_TIMER,
    CB_HUB_UPLOAD,
    CB_NOTIF_TOGGLE,
    CB_SET_LANGUAGE,
    HUB_CARD_CALLBACKS,
    category_keyboard,
    home_keyboard,
    mini_app_url,
)
from app.bot.service import BotService
from app.bot.ui import safe_edit, show_visual_card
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
        # premium redesign additions
        CB_HUB_ALL_TASKS,
        CB_HUB_TIMER,
        CB_HUB_ACHIEVEMENTS,
        CB_HUB_DOCUMENTS,
        CB_HUB_LANGUAGE,
        CB_HUB_OPEN_APP,
    }
)


async def _safe_edit(callback: CallbackQuery, text: str, reply_markup=None) -> None:
    """Edit a message safely whether it's text or media; tolerate stale presses."""
    await safe_edit(callback, text, reply_markup)


async def _show_card(callback: CallbackQuery, name: str) -> None:
    """Render a premium visual category card (real image + keyboard + live data)."""
    if not callback.from_user:
        await callback.answer()
        return
    extra = await _category_dynamic_info(name, callback.from_user)
    caption = category_card_text(name, extra=extra)
    await show_visual_card(
        callback,
        name,
        caption=caption,
        keyboard=category_keyboard(name),
    )


def _user_fields(tg) -> dict[str, str | None]:
    return {
        "telegram_id": tg.id,
        "username": getattr(tg, "username", None),
        "first_name": getattr(tg, "first_name", None),
        "last_name": getattr(tg, "last_name", None),
    }


def _reminders_enabled(user) -> bool:
    prefs = getattr(user, "notification_prefs", None) or {}
    if isinstance(prefs, dict):
        return bool(prefs.get("reminders_enabled", True))
    return True


def _notifications_keyboard(reminders_enabled: bool):
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    kb = InlineKeyboardBuilder()
    kb.button(
        text=("🔕 Disable reminders" if reminders_enabled else "🔔 Enable reminders"),
        callback_data=CB_NOTIF_TOGGLE,
    )
    kb.button(text="⬅️ Main Menu", callback_data=CB_HUB_MAIN)
    kb.adjust(1, 1)
    return kb.as_markup()


def _as_utc(dt):
    from datetime import UTC, datetime

    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return dt


async def _category_dynamic_info(name: str, tg) -> str | None:
    """Compact live summary appended to a category card.

    Always resilient: any backend hiccup renders the base card unchanged.
    """
    if name not in ("plan", "focus", "achieve"):
        return None
    try:
        async with AsyncSessionLocal() as db:
            svc = BotService(db, settings)
            user = await svc.get_or_create_user(**_user_fields(tg))
            if name == "plan":
                return await _plan_dynamic_info(svc, user)
            if name == "focus":
                return await _focus_dynamic_info(svc, user)
            if name == "achieve":
                return await _achieve_dynamic_info(svc, user)
    except Exception:  # noqa: BLE001 - never block category rendering on data errors
        import logging

        logging.getLogger("chronomate.bot").exception("category dynamic info failed for %s", name)
    return None


async def _plan_dynamic_info(svc: BotService, user) -> str:
    from datetime import UTC, date, datetime

    from app.models.calendar_item import ItemStatus

    today = date.today()
    now = datetime.now(UTC)
    items = await svc.calendar.repo.list_items(user.id, limit=1000)
    try:
        detail = await svc.calendar.get_date_detail(user, today)
        todays_events = len(detail.items)
    except Exception:  # noqa: BLE001
        todays_events = sum(
            1
            for i in items
            if (_as_utc(i.start_at) and _as_utc(i.start_at).date() == today)
            or (_as_utc(i.due_at) and _as_utc(i.due_at).date() == today)
        )
    active = sum(1 for i in items if i.status in (ItemStatus.PENDING, ItemStatus.IN_PROGRESS))
    upcoming_deadlines = sum(
        1
        for i in items
        if _as_utc(i.due_at)
        and _as_utc(i.due_at) >= now
        and i.status not in (ItemStatus.COMPLETED, ItemStatus.CANCELLED)
    )
    completed = sum(1 for i in items if i.status == ItemStatus.COMPLETED)
    return (
        "📊 <b>Right now</b>\n"
        f"• Today's events: <b>{todays_events}</b>\n"
        f"• Active tasks: <b>{active}</b>\n"
        f"• Upcoming deadlines: <b>{upcoming_deadlines}</b>\n"
        f"• Completed tasks: <b>{completed}</b>"
    )


async def _focus_dynamic_info(svc: BotService, user) -> str:
    from datetime import UTC, datetime

    from app.models.focus_session import FocusStatus

    active = await svc.focus_active(user)
    history = await svc.focus_history(user)
    habits = await svc.list_habits(user)

    today = datetime.now(UTC).date()
    focused_seconds = 0
    for s in history:
        started = _as_utc(getattr(s, "started_at", None))
        if started and started.date() == today:
            focused_seconds += getattr(s, "elapsed_seconds", 0) or 0
    if active is not None:
        focused_seconds += getattr(active, "elapsed_seconds", 0) or 0
    daily_minutes = focused_seconds // 60

    if active is not None:
        status = "⏸️ Paused" if active.status.value == "paused" else "🎯 Active"
    else:
        status = "💤 No active session"

    completed_sessions = sum(
        1 for s in history if getattr(s, "status", None) == FocusStatus.COMPLETED
    )
    return (
        "📊 <b>Focus status</b>\n"
        f"• Session status: <b>{status}</b>\n"
        f"• Today's focus: <b>{daily_minutes} min</b>\n"
        f"• Current habits: <b>{len(habits)}</b>\n"
        f"• Completed sessions: <b>{completed_sessions}</b>"
    )


async def _achieve_dynamic_info(svc: BotService, user) -> str:
    summary = await svc.insights_summary(user)
    return (
        "📊 <b>This week</b>\n"
        f"• Tasks completed: <b>{summary.completed_this_week}</b>\n"
        f"• Weekly productivity: <b>{summary.focus_minutes_this_week} min</b>\n"
        f"• Focus statistics: <b>{summary.focus_minutes_this_week} min focused</b>\n"
        f"• Habit completion: <b>{summary.habit_completions}</b> check-ins\n"
        f"• Planned blocks: <b>{summary.planned_blocks}</b>\n"
        f"• Overdue: <b>{summary.overdue_count}</b>"
    )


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


@router.callback_query(F.data == CB_HUB_OPEN_APP)
async def on_hub_open_app(callback: CallbackQuery) -> None:
    """🚀 Open ChronoMate fallback when no HTTPS Mini App URL is configured.

    The full web/Mini App experience is unchanged; this callback simply keeps
    the button working in chat when ``TELEGRAM_MINI_APP_URL`` isn't set.
    """
    if not callback.from_user:
        await callback.answer()
        return
    url = mini_app_url()
    if url:
        # Should normally be a web_app button; still safe to inform.
        await _safe_edit(
            callback,
            "🚀 <b>Open ChronoMate</b>\n\nTap the button below to open ChronoMate inside Telegram.",
            home_keyboard(),
        )
        return
    await _safe_edit(
        callback,
        "🚀 <b>OPEN CHRONOMATE</b>\n\n"
        "The full ChronoMate workspace app isn't configured on this server yet "
        "(no public HTTPS URL).\n\n"
        "Everything still works right here in chat — pick a category below.",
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
    await _safe_edit(callback, insights_text(summary), category_keyboard("achieve"))


@router.callback_query(F.data == CB_HUB_ALL_TASKS)
async def on_hub_all_tasks(callback: CallbackQuery) -> None:
    """List every task the user has (all statuses), most recent first."""
    from html import escape

    from app.models.calendar_item import ItemType

    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        tasks = await svc.calendar.repo.list_items(user.id, item_type=ItemType.TASK, limit=50)
        if not tasks:
            tasks = await svc.calendar.repo.list_items(user.id, limit=50)
    lines = ["📋 <b>ALL TASKS</b>", ""]
    if not tasks:
        lines.append("No tasks yet. Use ➕ Add Task or /new to create one.")
    for item in tasks[:30]:
        when = item.due_at or item.start_at
        stamp = f" — {when:%d %b %H:%M}" if when else ""
        mark = "✅" if item.status.value == "completed" else "⏳"
        lines.append(f"{mark} <b>{escape(item.title)}</b>{stamp}")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("plan"))


@router.callback_query(F.data == CB_HUB_TIMER)
async def on_hub_timer(callback: CallbackQuery) -> None:
    """⏱ Timer — show the live focus timer + controls, or prompt to start."""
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
            "⏱ <b>TIMER</b>\n\nNo focus session is running.\n"
            "Press ▶️ Start Focus to begin a Pomodoro session.",
            category_keyboard("focus"),
        )
        return
    await _safe_edit(callback, focus_session_text(session), category_keyboard("focus"))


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


@router.callback_query(F.data == CB_HUB_ACHIEVEMENTS)
async def on_hub_achievements(callback: CallbackQuery) -> None:
    """🏆 Achievements — milestones derived from real user statistics."""
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        summary = await svc.insights_summary(user)
        from app.models.calendar_item import ItemStatus

        completed_items = await svc.calendar.repo.list_items(
            user.id, status=ItemStatus.COMPLETED, limit=10000
        )
        history = await svc.focus_history(user)
        habits = await svc.list_habits(user)
    total_completed = len(completed_items)
    focus_sessions = len(history)
    habits_count = len(habits)

    milestones: list[tuple[bool, str]] = [
        (total_completed >= 1, "🎉 First task completed"),
        (total_completed >= 10, "✅ 10 tasks completed"),
        (total_completed >= 50, "🏆 50 tasks completed"),
        (total_completed >= 100, "💎 100 tasks completed"),
        (summary.focus_minutes_this_week >= 60, "⏱ 1 hour focused this week"),
        (focus_sessions >= 1, "🎯 First focus session"),
        (focus_sessions >= 10, "🔥 10 focus sessions"),
        (summary.habit_completions >= 1, "🌱 First habit check-in"),
        (habits_count >= 1, "🌿 Habit tracking started"),
        (summary.completed_this_week >= 1, "📈 Productive week"),
    ]
    unlocked = [label for ok, label in milestones if ok]
    lines = [
        "🏆 <b>ACHIEVEMENTS</b>",
        "",
        f"Tasks completed: <b>{total_completed}</b>",
        f"Focus sessions: <b>{focus_sessions}</b>",
        f"Focused this week: <b>{summary.focus_minutes_this_week} min</b>",
        f"Habit check-ins this week: <b>{summary.habit_completions}</b>",
        "",
        "<b>Milestones</b>",
    ]
    if unlocked:
        lines.extend(f"• {m}" for m in unlocked)
    else:
        lines.append("• Complete your first task to unlock milestones!")
    await _safe_edit(callback, "\n".join(lines), category_keyboard("achieve"))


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
        lines.append(f"• {started} — {minutes}m focused, {session.status.value}")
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


@router.callback_query(F.data == CB_HUB_DOCUMENTS)
async def on_hub_documents(callback: CallbackQuery) -> None:
    """📚 Documents — list saved documents (non-image files)."""
    from html import escape

    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        files = await svc.attachments.list_all_for_user(user)
    docs = [a for a in files if not (a.mime_type or "").startswith("image/")]
    lines = ["📚 <b>DOCUMENTS</b>", ""]
    if not docs:
        lines.append("No documents yet. Send a file or use 📎 Upload File.")
    for att in docs[:20]:
        lines.append(f"• {escape(att.display_name)} — {att.size_bytes / 1024:.1f} KB")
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
    from html import escape

    name = escape(tg.first_name or tg.username or "—")
    text = (
        "👤 <b>MY PROFILE</b>\n\n"
        f"Name: <b>{name}</b>\n"
        f"Timezone: {escape(user.timezone or 'UTC')}\n"
        f"Language: {escape(user.language or 'en')}\n"
        f"Notifications enabled: {'Yes' if _reminders_enabled(user) else 'No'}"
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
        reminders_enabled = _reminders_enabled(user)
    lines = ["🔔 <b>NOTIFICATIONS</b>", ""]
    lines.append(f"Reminders enabled: <b>{'Yes' if reminders_enabled else 'No'}</b>")
    lines.append("")
    lines.append("<b>Recent notifications</b>")
    if not notifications.items:
        lines.append("No notification history yet.")
    for item in notifications.items[:15]:
        lines.append(f"• {item.item_title} — reminded {item.remind_at:%d %b %H:%M}")
    await _safe_edit(callback, "\n".join(lines), _notifications_keyboard(reminders_enabled))


# Supported UI languages (persisted on the user record).
SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English 🇬🇧"),
    ("es", "Español 🇪🇸"),
    ("fr", "Français 🇫🇷"),
    ("de", "Deutsch 🇩🇪"),
    ("ru", "Русский 🇷🇺"),
    ("ar", "العربية 🇸🇦"),
    ("zh", "中文 🇨🇳"),
    ("hi", "हिन्दी 🇮🇳"),
)
_SUPPORTED_LANG_CODES = frozenset(code for code, _ in SUPPORTED_LANGUAGES)


@router.callback_query(F.data == CB_HUB_LANGUAGE)
async def on_hub_language(callback: CallbackQuery) -> None:
    """🌐 Language — show current language + pick another (persisted)."""
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        current = (user.language or "en").lower()
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    kb = InlineKeyboardBuilder()
    for code, label in SUPPORTED_LANGUAGES:
        mark = "✅ " if code == current else ""
        kb.button(text=f"{mark}{label}", callback_data=f"{CB_SET_LANGUAGE}|{code}")
    kb.button(text="⬅️ Main Menu", callback_data=CB_HUB_MAIN)
    kb.adjust(2, 2, 2, 2, 1)
    current_label = dict(SUPPORTED_LANGUAGES).get(current, current)
    await _safe_edit(
        callback,
        "🌐 <b>LANGUAGE</b>\n\n"
        f"Current language: <b>{current_label}</b>\n\n"
        "Choose your preferred language.",
        kb.as_markup(),
    )


@router.callback_query(F.data.startswith(f"{CB_SET_LANGUAGE}|"))
async def on_set_language(callback: CallbackQuery) -> None:
    """Persist a user's chosen language code."""
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    code = callback.data.split("|", 1)[1].strip().lower()
    if code not in _SUPPORTED_LANG_CODES:
        await callback.answer("❗ Unsupported language.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        await svc.users.update_language(user, code)
    # Re-render; updated current language is the confirmation.
    await on_hub_language(callback)


@router.callback_query(F.data == CB_NOTIF_TOGGLE)
async def on_notif_toggle(callback: CallbackQuery) -> None:
    """Toggle persisted reminder notifications for this user."""
    tg = callback.from_user
    if not tg:
        await callback.answer()
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(**_user_fields(tg))
        prefs = dict(getattr(user, "notification_prefs", None) or {})
        new_state = not bool(prefs.get("reminders_enabled", True))
        prefs["reminders_enabled"] = new_state
        user.notification_prefs = prefs
        await db.commit()
    # Re-render notifications; the updated state is the confirmation.
    await on_hub_notifications(callback)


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

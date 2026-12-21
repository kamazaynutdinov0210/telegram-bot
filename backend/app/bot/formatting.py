"""Message text formatting for ChronoMate Telegram cards and date details."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape

from app.models.calendar_item import ItemPriority, ItemStatus, ItemType

_TYPE_EMOJI = {
    ItemType.EVENT: "📅",
    ItemType.ASSIGNMENT: "📚",
    ItemType.EXAM: "📝",
    ItemType.TASK: "✅",
}

_STATUS_EMOJI = {
    ItemStatus.PENDING: "⏳",
    ItemStatus.IN_PROGRESS: "🔄",
    ItemStatus.COMPLETED: "✅",
    ItemStatus.CANCELLED: "🚫",
}

_PRIORITY_EMOJI = {
    ItemPriority.LOW: "🟢",
    ItemPriority.MEDIUM: "🟡",
    ItemPriority.HIGH: "🟠",
    ItemPriority.URGENT: "🔴",
}


def _fmt_dt(dt: datetime | None, tz_name: str | None = None) -> str:
    if dt is None:
        return "—"
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(tz_name) if tz_name else None
    except Exception:
        tz = None
    local = dt.astimezone(tz) if tz else dt
    return local.strftime("%a %d %b %Y, %H:%M") + (f" ({tz_name or 'UTC'})")


def item_card_text(
    *,
    title: str,
    item_type: ItemType,
    priority: ItemPriority,
    status: ItemStatus,
    start_at: datetime | None,
    end_at: datetime | None,
    due_at: datetime | None,
    all_day: bool,
    timezone: str | None,
    course_name: str | None = None,
    location: str | None = None,
    description: str | None = None,
    attachment_count: int = 0,
    reminder_line: str | None = None,
) -> str:
    """Render a single interactive event card."""
    lines: list[str] = []
    lines.append(f"{_TYPE_EMOJI.get(item_type, '📅')} <b>{escape(title)}</b>")
    lines.append(
        f"{_STATUS_EMOJI.get(status, '⏳')} {status.value.capitalize()}  •  "
        f"{_PRIORITY_EMOJI.get(priority, '🟡')} {priority.value.capitalize()}"
    )

    details: list[str] = []
    if all_day:
        details.append("All day")
    if start_at:
        details.append(f"Starts: {_fmt_dt(start_at, timezone)}")
    if end_at and end_at != start_at:
        details.append(f"Ends: {_fmt_dt(end_at, timezone)}")
    if due_at:
        details.append(f"Due: {_fmt_dt(due_at, timezone)}")
    if course_name:
        details.append(f"Course: {escape(course_name)}")
    if location:
        details.append(f"Location: {escape(location)}")
    if attachment_count:
        details.append(f"Attachments: {attachment_count}")
    if details:
        lines.append(" | ".join(details))

    if description:
        lines.append(f"\n<i>{escape(description)}</i>")

    if reminder_line:
        lines.append(f"\n{reminder_line}")

    return "\n".join(lines)


def date_header_text(target_date_str: str, timezone: str, total: int) -> str:
    return (
        f"🗓 <b>{escape(target_date_str)}</b>\n"
        f"🌐 Timezone: <code>{escape(timezone)}</code>\n"
        f"📋 {total} item{'s' if total != 1 else ''} scheduled or due today."
    )


def _local_hhmm(dt: datetime, tz_name: str | None) -> str:
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(tz_name) if tz_name else None
    except Exception:
        tz = None
    if dt.tzinfo is None:
        # Stored times are UTC; some drivers (SQLite) return them naive.
        dt = dt.replace(tzinfo=UTC)
    return (dt.astimezone(tz) if tz else dt).strftime("%H:%M")


def date_agenda_text(target_date, timezone: str, items) -> str:
    """Compact one-message agenda for a day (design direction A).

    One line per item: type emoji, time, bold title, then location/course on
    the same line. Completed items are struck through. Ends with a summary.
    """
    lines = [f"📅 <b>{target_date.strftime('%A, %d %B').replace(' 0', ' ')}</b>", ""]
    due_count = 0
    done_count = 0
    for item in items:
        done = item.status == ItemStatus.COMPLETED
        done_count += done
        if item.all_day:
            when = "all day"
        elif item.start_at:
            when = _local_hhmm(item.start_at, timezone)
        elif item.due_at:
            when = _local_hhmm(item.due_at, timezone)
        else:
            when = "—"
        is_due = item.due_at is not None and item.start_at is None
        due_count += is_due and not done
        title = f"<b>{escape(item.title)}</b>"
        if done:
            title = f"<s>{title}</s>"
        extra = " · ".join(escape(x) for x in (item.location, item.course_name) if x)
        icon = "✅" if done else _TYPE_EMOJI.get(item.item_type, "📅")
        line = f"{icon} <code>{when}</code>  {title}"
        if is_due and not done:
            line += " — due"
        if extra:
            line += f"\n      <i>{extra}</i>"
        lines.append(line)

    total = len(items)
    summary = [f"{total} item{'s' if total != 1 else ''}"]
    if due_count:
        summary.append(f"{due_count} due today")
    if done_count:
        summary.append(f"{done_count} done")
    lines += ["", " · ".join(summary), f"🌐 <code>{escape(timezone)}</code>"]
    return "\n".join(lines)


def empty_date_text(target_date_str: str, timezone: str) -> str:
    return (
        f"🗓 <b>{escape(target_date_str)}</b>\n"
        f"🌐 Timezone: <code>{escape(timezone)}</code>\n\n"
        f"No events or assignments on this date. Use /new to create one."
    )


def workspace_card_text(workspace) -> str:
    """Render an assignment workspace summary for Telegram."""
    from html import escape

    lines = ["📋 <b>Assignment workspace</b>", "", f"<b>{escape(workspace.title)}</b>"]
    if workspace.course_name:
        lines.append(f"Course: {escape(workspace.course_name)}")
    if workspace.release_at:
        lines.append(f"🔓 Released: {_fmt_dt(workspace.release_at)}")
    if workspace.due_at:
        lines.append(f"⏰ Due: {_fmt_dt(workspace.due_at)}")
    lines.append(
        f"{_STATUS_EMOJI.get(workspace.status, '⏳')} {workspace.status.value}  •  "
        f"{_PRIORITY_EMOJI.get(workspace.priority, '🟡')} {workspace.priority.value}"
    )

    if workspace.progress.total:
        lines.append(
            f"\n☑️ Progress: {workspace.progress.done}/{workspace.progress.total}"
            f" ({workspace.progress.percent}%)"
        )
        for step in workspace.checklist:
            mark = "✅" if step.done else "⬜"
            lines.append(f"  {mark} {escape(step.text)}")

    if workspace.notes:
        lines.append(f"\n📝 Notes: {escape(workspace.notes)}")
    if workspace.submission_link:
        lines.append(f"\n🔗 {escape(workspace.submission_link)}")

    if workspace.files_by_purpose:
        lines.append("\n📎 Files by purpose:")
        for group in workspace.files_by_purpose:
            names = ", ".join(escape(a.display_name) for a in group.attachments)
            lines.append(f"  • {group.purpose.value}: {names}")

    return "\n".join(lines)


def focus_session_text(session) -> str:
    """Render an active/paused focus session for Telegram."""
    from html import escape

    title = session.item_title or "General focus session"
    status_icon = "⏸️" if session.status.value == "paused" else "🎯"
    elapsed = f"{session.elapsed_seconds // 60}m {session.elapsed_seconds % 60}s"
    remaining = f"{session.remaining_seconds // 60}m"
    lines = [
        f"{status_icon} <b>Focus session</b>",
        f"📚 {escape(title)}",
        f"⏱️ {elapsed} elapsed • {remaining} remaining of {session.planned_minutes}m",
        f"☕ Break: {session.break_minutes}m • Status: {session.status.value}",
    ]
    if session.item_notes:
        lines.append(f"\n📝 {escape(session.item_notes)}")
    if session.files:
        names = ", ".join(escape(f.display_name) for f in session.files[:5])
        lines.append(f"\n📎 Files: {names}")
    return "\n".join(lines)


def focus_settings_text(settings) -> str:
    """Render focus preferences for Telegram."""
    return (
        "🔔 <b>Focus settings</b>\n\n"
        f"⏱️ Session length: {settings.session_minutes} min\n"
        f"☕ Break after: {settings.break_minutes} min\n"
        f"✅ Record completed sessions: {'Yes' if settings.record_completed else 'No'}\n\n"
        "Use the ▶️ Start Focus button to begin a Pomodoro session."
    )


def onboarding_status_text(status) -> str:
    """Render persisted personalization/onboarding status for Telegram."""
    mode = str(status.planning_mode) if status.planning_mode else "—"
    return (
        "🎨 <b>Personalization</b>\n\n"
        f"✅ Onboarding completed: {'Yes' if status.completed else 'No'}\n"
        f"🌐 Timezone: {escape(status.timezone)}\n"
        f"🧭 Planning mode: {escape(mode)}\n"
        f"🕘 Working hours: {status.working_hours_start} – {status.working_hours_end}\n"
        f"⏳ Buffer: {status.buffer_minutes} min\n"
        f"🔔 Daily digest: {'Yes' if status.notification_prefs.daily_digest else 'No'}\n"
        f"📅 Weekly review: {'Yes' if status.notification_prefs.weekly_review else 'No'}"
    )


def attachments_list_text(count: int) -> str:
    if count == 0:
        return "No attachments."
    return f"📎 {count} attachment{'s' if count != 1 else ''} attached."


PRODUCT_NAME = "ChronoMate"

WELCOME_TAGLINE = "PLAN • FOCUS • ACHIEVE"

# Exact premium welcome caption (see /start).
WELCOME_CAPTION = (
    "✨ Welcome to ChronoMate!\n\n"
    "Your personal productivity companion.\n\n"
    "Plan your schedule, protect your focus, organize your study materials, "
    "and track your achievements — all directly inside Telegram.\n\n"
    "Choose where you want to start:"
)

CATEGORY_TITLES: dict[str, str] = {
    "plan": "📅 PLAN CENTER",
    "focus": "🎯 FOCUS CENTER",
    "achieve": "📈 ACHIEVEMENT CENTER",
    "library": "📚 YOUR LIBRARY",
    "settings": "⚙️ SETTINGS & SUPPORT",
    "help": "❓ HELP",
    "main": "🏠 HOME",
}

CATEGORY_DESCRIPTIONS: dict[str, str] = {
    "plan": "Your personal command center for schedules, tasks, assignments, and deadlines.",
    "focus": "Protect your attention and build productive habits.",
    "achieve": "Track your progress and understand your productivity.",
    "library": "Organize your study materials and personal resources.",
    "settings": "Manage your profile, notifications, language, appearance, backups, and help.",
    "help": "Answers and shortcuts for using ChronoMate in Telegram.",
    "main": "Your ChronoMate workspace, organized around five categories.",
}


def welcome_text(
    first_name: str | None = None,
    *,
    app_configured: bool = False,
    onboarding: bool = False,
) -> str:
    """Premium branded welcome caption (parameters kept for backwards compatibility)."""
    return WELCOME_CAPTION


def category_card_text(name: str, extra: str | None = None) -> str:
    """Branded card header + optional dynamic info above a category keyboard."""
    key = name if name in CATEGORY_TITLES else "help"
    title = escape(CATEGORY_TITLES[key])
    description = escape(CATEGORY_DESCRIPTIONS[key])
    blocks = [f"<b>{title}</b>", description]
    if extra:
        blocks.append(extra.strip())
    return "\n\n".join(blocks)


def help_text() -> str:
    return (
        "<b>ChronoMate</b>\nCalendar, coursework and focus — in Telegram.\n\n"
        "<b>Plan</b>\n"
        "/today — today's schedule\n"
        "/date YYYY-MM-DD — open a date\n"
        "/new &lt;text&gt; — quick capture "
        '(e.g. <i>"CS301 Lab due Friday 5pm"</i>)\n'
        "/items — tasks and assignments\n"
        "/deadlines — deadline warnings\n"
        "/courses — courses and grades\n"
        "/plan — daily time blocks\n\n"
        "<b>Focus</b>\n"
        "/focus — focus session\n"
        "/habits — habits and check-ins\n"
        "/review — weekly review\n"
        "/insights — progress overview\n\n"
        "<b>Library</b>\n"
        "/search — find items and files\n"
        "/backup — export your data\n\n"
        "<b>Settings</b>\n"
        "/settings — timezone and calendar\n"
        "/help — this guide\n\n"
        "Send a document or forward a message to capture it. "
        "Reminders are managed from each event card."
    )


__all__ = [
    "item_card_text",
    "date_header_text",
    "date_agenda_text",
    "empty_date_text",
    "attachments_list_text",
    "workspace_card_text",
    "focus_session_text",
    "focus_settings_text",
    "onboarding_status_text",
    "help_text",
    "PRODUCT_NAME",
    "WELCOME_CAPTION",
    "WELCOME_TAGLINE",
    "CATEGORY_TITLES",
    "CATEGORY_DESCRIPTIONS",
    "welcome_text",
    "category_card_text",
]

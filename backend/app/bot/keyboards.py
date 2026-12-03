"""Inline keyboard builders for ChronoMate Telegram event cards and flows.

All callback data strings are short, opaque identifiers parsed by the callback
router in ``app/bot/handlers/callbacks.py``.
"""

from __future__ import annotations

from uuid import UUID

from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.core.config import get_settings
from app.models.calendar_item import ItemPriority, ItemType

# ---------------------------------------------------------------------------
# Callback data prefixes
# ---------------------------------------------------------------------------
CB_ITEM_VIEW = "item:view"
CB_ITEM_EDIT = "item:edit"
CB_ITEM_RESCHEDULE = "item:reschedule"
CB_ITEM_COMPLETE = "item:complete"
CB_ITEM_DELETE = "item:delete"
CB_ITEM_ATTACH = "item:attach"
CB_ITEM_REMINDERS = "item:reminders"
CB_ITEM_WORKSPACE = "item:workspace"
CB_ITEM_FILES = "item:files"
CB_ITEM_BACK_DATE = "item:back:date"
CB_ITEM_BACK_LIST = "item:back:list"

CB_ATTACH_VIEW = "attach:view"
CB_ATTACH_DOWNLOAD = "attach:download"
CB_ATTACH_RENAME = "attach:rename"
CB_ATTACH_DELETE = "attach:delete"
CB_ATTACH_BACK_ITEM = "attach:back:item"

CB_REMINDER_VIEW = "rem:view"
CB_REMINDER_SNOOZE = "rem:snooze"
CB_REMINDER_CANCEL = "rem:cancel"
CB_REMINDER_BACK_ITEM = "rem:back:item"

CB_DATE_TODAY = "date:today"
CB_DATE_PREV = "date:prev"
CB_DATE_NEXT = "date:next"
CB_DATE_PICKER = "date:pick"

CB_MAIN_MENU = "menu:main"
CB_SETTINGS = "menu:settings"
CB_SETTINGS_TZ = "settings:tz"
CB_SETTINGS_GCAL = "settings:gcal"

CB_QUICK_ADD = "quick:add"
CB_QUICK_ADD_CONFIRM = "quick:add:confirm"
CB_QUICK_ADD_CANCEL = "quick:add:cancel"

# Smart Capture Inbox
CB_CAPTURE_CREATE = "capture:create"
CB_CAPTURE_EDIT = "capture:edit"
CB_CAPTURE_TYPE = "capture:type"
CB_CAPTURE_PRIORITY = "capture:priority"
CB_CAPTURE_CANCEL = "capture:cancel"

# Deadline intelligence
CB_DEADLINE_DISMISS = "deadline:dismiss"

# Focus mode
CB_FOCUS_START = "focus:start"
CB_FOCUS_PAUSE = "focus:pause"
CB_FOCUS_RESUME = "focus:resume"
CB_FOCUS_FINISH = "focus:finish"
CB_FOCUS_CANCEL = "focus:cancel"

# Chat-first category navigation (all actions work without the Mini App)
CB_HUB_MAIN = "hub:main"
CB_HUB_PLAN = "hub:plan"
CB_HUB_FOCUS = "hub:focus"
CB_HUB_ACHIEVE = "hub:achieve"
CB_HUB_LIBRARY = "hub:library"
CB_HUB_SETTINGS = "hub:settings"
CB_HUB_HELP = "hub:help"

# Category actions backed by existing bot services/FSM flows
CB_HUB_ADD_TASK = "hub:add:task"
CB_HUB_ADD_EVENT = "hub:add:event"
CB_HUB_ADD_ASSIGNMENT = "hub:add:assignment"
CB_HUB_DEADLINES = "hub:deadlines"
CB_HUB_COURSES = "hub:courses"
CB_HUB_HABITS = "hub:habits"
CB_HUB_INSIGHTS = "hub:insights"
CB_HUB_REVIEW = "hub:review"
CB_HUB_COMPLETED = "hub:completed"
CB_HUB_SEARCH = "hub:search"
CB_HUB_BACKUP = "hub:backup"

CB_MENU_FILES = "menu:files"
CB_MENU_HELP = "menu:help"

CB_HUB_CALENDAR = "hub:calendar"
CB_HUB_RECURRING = "hub:recurring"
CB_HUB_FOCUS_STATUS = "hub:focus:status"
CB_HUB_FOCUS_SETTINGS = "hub:focus:settings"
CB_HUB_FILES = "hub:files"
CB_HUB_NOTES = "hub:notes"
CB_HUB_FOLDERS = "hub:folders"
CB_HUB_PROJECTS = "hub:projects"
CB_HUB_PROFILE = "hub:profile"
CB_HUB_NOTIFICATIONS = "hub:notifications"
CB_HUB_SUPPORT = "hub:support"
CB_HUB_RECENT = "hub:recent"
CB_HUB_PERSONALIZATION = "hub:personalization"
CB_HUB_UPLOAD = "hub:upload"
CB_HUB_FOCUS_HISTORY = "hub:focus:history"
CB_HUB_PROGRESS = "hub:progress"

# Premium category redesign callbacks
CB_HUB_ALL_TASKS = "hub:all_tasks"
CB_HUB_TIMER = "hub:timer"
CB_HUB_ACHIEVEMENTS = "hub:achievements"
CB_HUB_DOCUMENTS = "hub:documents"
CB_HUB_LANGUAGE = "hub:language"
CB_SET_LANGUAGE = "set:lang"
CB_HUB_OPEN_APP = "hub:open_app"
CB_NOTIF_TOGGLE = "notif:toggle"

HUB_CARD_CALLBACKS = (
    CB_HUB_MAIN,
    CB_HUB_PLAN,
    CB_HUB_FOCUS,
    CB_HUB_ACHIEVE,
    CB_HUB_LIBRARY,
    CB_HUB_SETTINGS,
    CB_HUB_HELP,
)


def _cb(action: str, item_id: UUID | str, **extra: str) -> str:
    parts = [action, str(item_id)]
    for k, v in extra.items():
        parts.append(f"{k}={v}")
    return "|".join(parts)


def item_card_keyboard(
    item_id: UUID | str,
    *,
    has_attachments: bool = False,
    has_pending_reminder: bool = False,
    can_reschedule: bool = True,
) -> InlineKeyboardMarkup:
    """Main interactive event card keyboard."""
    kb = InlineKeyboardBuilder()

    kb.button(
        text="✏️ Edit",
        callback_data=_cb(CB_ITEM_EDIT, item_id),
    )
    kb.button(
        text="📅 Reschedule",
        callback_data=_cb(CB_ITEM_RESCHEDULE, item_id),
    )
    kb.button(
        text="📋 Workspace",
        callback_data=_cb(CB_ITEM_WORKSPACE, item_id),
    )
    if has_attachments:
        kb.button(
            text="📎 Attachments",
            callback_data=_cb(CB_ITEM_ATTACH, item_id),
        )
    kb.button(
        text="🔔 Reminders" + (" ✅" if has_pending_reminder else ""),
        callback_data=_cb(CB_ITEM_REMINDERS, item_id),
    )
    status_toggle = "✅ Complete" if True else "⏳ Reopen"
    kb.button(
        text=status_toggle,
        callback_data=_cb(CB_ITEM_COMPLETE, item_id),
    )
    kb.button(
        text="🗑️ Delete",
        callback_data=_cb(CB_ITEM_DELETE, item_id),
    )
    kb.button(
        text="🔙 Back to date",
        callback_data=_cb(CB_ITEM_BACK_DATE, item_id),
    )
    if has_attachments:
        kb.adjust(2, 2, 2, 2)
    else:
        kb.adjust(2, 2, 2, 1)
    return kb.as_markup()


def item_attachment_keyboard(item_id: UUID | str) -> InlineKeyboardMarkup:
    """Keyboard shown when viewing attachments of an item."""
    kb = InlineKeyboardBuilder()
    kb.button(
        text="📤 Add file",
        callback_data=_cb(CB_ITEM_ATTACH, item_id),
    )
    kb.button(
        text="🔙 Back to item",
        callback_data=_cb(CB_ITEM_VIEW, item_id),
    )
    kb.adjust(1, 1)
    return kb.as_markup()


def attachment_action_keyboard(
    attachment_id: UUID | str,
    item_id: UUID | str,
    *,
    previewable: bool = False,
) -> InlineKeyboardMarkup:
    """Keyboard for a single attachment's quick actions."""
    kb = InlineKeyboardBuilder()
    kb.button(
        text="⬇️ Download",
        callback_data=_cb(CB_ATTACH_DOWNLOAD, attachment_id),
    )
    if previewable:
        kb.button(
            text="👁️ Preview",
            callback_data=_cb(CB_ATTACH_VIEW, attachment_id),
        )
    kb.button(
        text="✏️ Rename",
        callback_data=_cb(CB_ATTACH_RENAME, attachment_id),
    )
    kb.button(
        text="🗑️ Remove",
        callback_data=_cb(CB_ATTACH_DELETE, attachment_id),
    )
    kb.button(
        text="🔙 Back to item",
        callback_data=_cb(CB_ITEM_VIEW, item_id),
    )
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def item_reminder_keyboard(item_id: UUID | str, has_pending: bool) -> InlineKeyboardMarkup:
    """Reminder management keyboard for an item."""
    kb = InlineKeyboardBuilder()
    if has_pending:
        kb.button(
            text="⏸️ Cancel reminder",
            callback_data=_cb(CB_REMINDER_CANCEL, item_id),
        )
        kb.button(
            text="😴 Snooze 10 min",
            callback_data=_cb(CB_REMINDER_SNOOZE, item_id),
        )
    else:
        kb.button(
            text="🔔 Set reminder",
            callback_data=_cb(CB_REMINDER_VIEW, item_id),
        )
    kb.button(
        text="🔙 Back to item",
        callback_data=_cb(CB_ITEM_VIEW, item_id),
    )
    kb.adjust(1, 1)
    return kb.as_markup()


def date_navigation_keyboard(
    target_iso: str, *, has_prev: bool = True, has_next: bool = True
) -> InlineKeyboardMarkup:
    """Date navigation controls shown under a date detail view."""
    kb = InlineKeyboardBuilder()
    kb.button(text="🗓 Today", callback_data=CB_DATE_TODAY)
    if has_prev:
        kb.button(text="◀️ Prev day", callback_data=_cb(CB_DATE_PREV, target_iso))
    if has_next:
        kb.button(text="Next day ▶️", callback_data=_cb(CB_DATE_NEXT, target_iso))
    kb.button(text="🔙 Main menu", callback_data=CB_MAIN_MENU)
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def priority_picker_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    labels = {
        ItemPriority.LOW: "🟢 Low",
        ItemPriority.MEDIUM: "🟡 Medium",
        ItemPriority.HIGH: "🟠 High",
        ItemPriority.URGENT: "🔴 Urgent",
    }
    for prio in (ItemPriority.LOW, ItemPriority.MEDIUM, ItemPriority.HIGH, ItemPriority.URGENT):
        kb.button(text=labels[prio], callback_data=f"prio:{prio.value}")
    kb.adjust(2, 2)
    return kb.as_markup()


def item_type_picker_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    labels = {
        ItemType.EVENT: "📅 Event",
        ItemType.ASSIGNMENT: "📚 Assignment",
        ItemType.EXAM: "📝 Exam",
        ItemType.TASK: "✅ Task",
    }
    for itype in (ItemType.EVENT, ItemType.ASSIGNMENT, ItemType.EXAM, ItemType.TASK):
        kb.button(text=labels[itype], callback_data=f"type:{itype.value}")
    kb.adjust(2, 2)
    return kb.as_markup()


def mini_app_url() -> str | None:
    """Return the configured Mini App URL only if Telegram can open it (HTTPS)."""
    url = (get_settings().TELEGRAM_MINI_APP_URL or "").strip()
    return url if url.startswith("https://") else None


def open_app_keyboard() -> InlineKeyboardMarkup | None:
    """Keyboard with a single button that opens the Mini App inside Telegram."""
    url = mini_app_url()
    if not url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 Open ChronoMate App", web_app=WebAppInfo(url=url))
    kb.adjust(1)
    return kb.as_markup()


def welcome_app_keyboard() -> InlineKeyboardMarkup | None:
    """Branded WebApp button shown only when a public HTTPS URL is configured."""
    url = mini_app_url()
    if not url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 Open ChronoMate", web_app=WebAppInfo(url=url))
    kb.adjust(1)
    return kb.as_markup()


def home_keyboard() -> InlineKeyboardMarkup:
    """Premium welcome category menu (real inline buttons).

    Row 1: 📅 Plan | 🎯 Focus
    Row 2: 📈 Achieve | 📚 Library
    Row 3: ⚙️ Settings & Help
    Row 4: 🚀 Open ChronoMate

    Every callback button always works without the Mini App. The final
    🚀 Open ChronoMate button is a real Telegram ``web_app`` button when a
    public HTTPS Mini App URL is configured; otherwise it falls back to a
    callback action so it is never a dead button.
    """
    kb = InlineKeyboardBuilder()
    kb.button(text="📅 Plan", callback_data=CB_HUB_PLAN)
    kb.button(text="🎯 Focus", callback_data=CB_HUB_FOCUS)
    kb.button(text="📈 Achieve", callback_data=CB_HUB_ACHIEVE)
    kb.button(text="📚 Library", callback_data=CB_HUB_LIBRARY)
    kb.button(text="⚙️ Settings & Help", callback_data=CB_HUB_SETTINGS)
    url = mini_app_url()
    if url:
        kb.button(text="🚀 Open ChronoMate", web_app=WebAppInfo(url=url))
    else:
        kb.button(text="🚀 Open ChronoMate", callback_data=CB_HUB_OPEN_APP)
    kb.adjust(2, 2, 1, 1)
    return kb.as_markup()


# Every action below is an existing bot flow (service method, callback, or FSM).
# Premium category layouts (see MASTER PROMPT — Telegram chat UI redesign).
CATEGORY_ACTIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "plan": (
        ("📆 Open Calendar", CB_DATE_TODAY),
        ("➕ Add Task", CB_HUB_ADD_TASK),
        ("📝 Add Assignment", CB_HUB_ADD_ASSIGNMENT),
        ("⏰ Deadlines", CB_HUB_DEADLINES),
        ("📁 Files & Folders", CB_HUB_FILES),
        ("📋 All Tasks", CB_HUB_ALL_TASKS),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
    "focus": (
        ("▶️ Start Focus", f"{CB_FOCUS_START}|none"),
        ("⏱ Timer", CB_HUB_TIMER),
        ("🌱 My Habits", CB_HUB_HABITS),
        ("📊 Focus History", CB_HUB_FOCUS_HISTORY),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
    "achieve": (
        ("📊 My Statistics", CB_HUB_INSIGHTS),
        ("🏆 Achievements", CB_HUB_ACHIEVEMENTS),
        ("📅 Weekly Review", CB_HUB_REVIEW),
        ("📈 Progress", CB_HUB_PROGRESS),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
    "library": (
        ("📁 My Files", CB_MENU_FILES),
        ("📂 Folders", CB_HUB_FOLDERS),
        ("📝 My Notes", CB_HUB_NOTES),
        ("📎 Upload File", CB_HUB_UPLOAD),
        ("🔍 Search Library", CB_HUB_SEARCH),
        ("📚 Documents", CB_HUB_DOCUMENTS),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
    "settings": (
        ("👤 My Profile", CB_HUB_PROFILE),
        ("🔔 Notifications", CB_HUB_NOTIFICATIONS),
        ("🌐 Language", CB_HUB_LANGUAGE),
        ("🎨 Appearance", CB_HUB_PERSONALIZATION),
        ("💾 Backup & Restore", CB_HUB_BACKUP),
        ("❓ Help", CB_HUB_HELP),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
    "help": (
        ("⚙️ Settings & Help", CB_HUB_SETTINGS),
        ("⬅️ Main Menu", CB_HUB_MAIN),
    ),
}

# Explicit row layout per category (matches the premium spec exactly).
_CATEGORY_ROWS: dict[str, tuple[int, ...]] = {
    "plan": (2, 2, 2, 1),
    "focus": (2, 2, 1),
    "achieve": (2, 2, 1),
    "library": (2, 2, 2, 1),
    "settings": (2, 2, 2, 1),
    "help": (1, 1),
}


def category_keyboard(name: str) -> InlineKeyboardMarkup:
    """Return the action keyboard for one category card."""
    if name == "main":
        return home_keyboard()
    key = name if name in CATEGORY_ACTIONS else "help"
    actions = CATEGORY_ACTIONS[key]
    kb = InlineKeyboardBuilder()
    for label, data in actions:
        kb.button(text=label, callback_data=data)
    kb.adjust(*_CATEGORY_ROWS.get(key, (2,)))
    return kb.as_markup()


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Backwards-compatible entrypoint for the new category-based home menu."""
    return home_keyboard()


def settings_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🌐 Timezone", callback_data=CB_SETTINGS_TZ)
    kb.button(text="📅 Google Calendar", callback_data=CB_SETTINGS_GCAL)
    kb.button(text="🔙 Main menu", callback_data=CB_MAIN_MENU)
    kb.adjust(1, 1, 1)
    return kb.as_markup()


def quick_add_confirm_keyboard(item_title: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Create", callback_data=CB_QUICK_ADD_CONFIRM)
    kb.button(text="✏️ Edit details", callback_data="quick:add:edit")
    kb.button(text="❌ Cancel", callback_data=CB_QUICK_ADD_CANCEL)
    kb.adjust(2, 1)
    return kb.as_markup()


def capture_review_keyboard(source_link: str | None = None) -> InlineKeyboardMarkup:
    """Editable-draft keyboard for the Smart Capture Inbox."""
    kb = InlineKeyboardBuilder()
    if source_link:
        kb.button(text="🔗 Open source", url=source_link)
    kb.button(text="✅ Create", callback_data=CB_CAPTURE_CREATE)
    kb.button(text="✏️ Edit text", callback_data=CB_CAPTURE_EDIT)
    kb.button(text="🔁 Type", callback_data=CB_CAPTURE_TYPE)
    kb.button(text="⚡ Priority", callback_data=CB_CAPTURE_PRIORITY)
    kb.button(text="❌ Cancel", callback_data=CB_CAPTURE_CANCEL)
    if source_link:
        kb.adjust(1, 2, 2, 1)
    else:
        kb.adjust(2, 2, 1)
    return kb.as_markup()


__all__ = [
    "CB_ITEM_VIEW",
    "CB_ITEM_EDIT",
    "CB_ITEM_RESCHEDULE",
    "CB_ITEM_COMPLETE",
    "CB_ITEM_DELETE",
    "CB_ITEM_ATTACH",
    "CB_ITEM_REMINDERS",
    "CB_ITEM_WORKSPACE",
    "CB_ITEM_FILES",
    "CB_ITEM_BACK_DATE",
    "CB_ITEM_BACK_LIST",
    "CB_ATTACH_VIEW",
    "CB_ATTACH_DOWNLOAD",
    "CB_ATTACH_RENAME",
    "CB_ATTACH_DELETE",
    "CB_ATTACH_BACK_ITEM",
    "CB_REMINDER_VIEW",
    "CB_REMINDER_SNOOZE",
    "CB_REMINDER_CANCEL",
    "CB_REMINDER_BACK_ITEM",
    "CB_DATE_TODAY",
    "CB_DATE_PREV",
    "CB_DATE_NEXT",
    "CB_DATE_PICKER",
    "CB_MAIN_MENU",
    "CB_SETTINGS",
    "CB_SETTINGS_TZ",
    "CB_SETTINGS_GCAL",
    "CB_QUICK_ADD",
    "CB_QUICK_ADD_CONFIRM",
    "CB_QUICK_ADD_CANCEL",
    "CB_CAPTURE_CREATE",
    "CB_CAPTURE_EDIT",
    "CB_CAPTURE_TYPE",
    "CB_CAPTURE_PRIORITY",
    "CB_CAPTURE_CANCEL",
    "CB_DEADLINE_DISMISS",
    "CB_FOCUS_START",
    "CB_FOCUS_PAUSE",
    "CB_FOCUS_RESUME",
    "CB_FOCUS_FINISH",
    "CB_FOCUS_CANCEL",
    "CB_HUB_MAIN",
    "CB_HUB_PLAN",
    "CB_HUB_FOCUS",
    "CB_HUB_ACHIEVE",
    "CB_HUB_LIBRARY",
    "CB_HUB_SETTINGS",
    "CB_HUB_HELP",
    "CB_HUB_ADD_TASK",
    "CB_HUB_ADD_EVENT",
    "CB_HUB_ADD_ASSIGNMENT",
    "CB_HUB_DEADLINES",
    "CB_HUB_COURSES",
    "CB_HUB_HABITS",
    "CB_HUB_INSIGHTS",
    "CB_HUB_REVIEW",
    "CB_HUB_COMPLETED",
    "CB_HUB_SEARCH",
    "CB_HUB_BACKUP",
    "CB_HUB_CALENDAR",
    "CB_HUB_RECURRING",
    "CB_HUB_FOCUS_STATUS",
    "CB_HUB_FOCUS_SETTINGS",
    "CB_HUB_FILES",
    "CB_HUB_NOTES",
    "CB_HUB_FOLDERS",
    "CB_HUB_PROJECTS",
    "CB_HUB_PROFILE",
    "CB_HUB_NOTIFICATIONS",
    "CB_HUB_SUPPORT",
    "CB_HUB_RECENT",
    "CB_HUB_PERSONALIZATION",
    "CB_HUB_UPLOAD",
    "CB_HUB_FOCUS_HISTORY",
    "CB_HUB_PROGRESS",
    "CB_HUB_ALL_TASKS",
    "CB_HUB_TIMER",
    "CB_HUB_ACHIEVEMENTS",
    "CB_HUB_DOCUMENTS",
    "CB_HUB_LANGUAGE",
    "CB_SET_LANGUAGE",
    "CB_HUB_OPEN_APP",
    "CB_NOTIF_TOGGLE",
    "CB_MENU_FILES",
    "CB_MENU_HELP",
    "HUB_CARD_CALLBACKS",
    "CATEGORY_ACTIONS",
    "item_card_keyboard",
    "item_attachment_keyboard",
    "attachment_action_keyboard",
    "item_reminder_keyboard",
    "date_navigation_keyboard",
    "priority_picker_keyboard",
    "item_type_picker_keyboard",
    "welcome_app_keyboard",
    "home_keyboard",
    "category_keyboard",
    "main_menu_keyboard",
    "settings_keyboard",
    "quick_add_confirm_keyboard",
    "capture_review_keyboard",
]

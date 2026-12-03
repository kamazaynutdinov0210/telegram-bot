"""Acceptance tests for the premium ChronoMate Telegram chat redesign.

Verifies REAL Telegram messages, inline keyboards, exact labels/layouts,
callback routing, safe editing, duplicate prevention, and working backend
wiring — not a visual mockup.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import keyboards
from app.bot.formatting import (
    CATEGORY_DESCRIPTIONS,
    CATEGORY_TITLES,
    WELCOME_CAPTION,
    WELCOME_TAGLINE,
    category_card_text,
    welcome_text,
)
from app.bot.handlers import callback_guard, hubs
from app.bot.keyboards import category_keyboard, home_keyboard
from app.bot.middleware import DeduplicateCallbackMiddleware
from app.bot.ui import safe_edit, safe_edit_message

# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _rows(markup) -> list[list]:
    return [list(row) for row in markup.inline_keyboard]


def _labels(markup) -> list[list[str]]:
    return [[b.text for b in row] for row in markup.inline_keyboard]


# --------------------------------------------------------------------------
# welcome screen /start
# --------------------------------------------------------------------------


def test_welcome_caption_exact_structure() -> None:
    caption = welcome_text()
    assert caption == WELCOME_CAPTION
    assert "✨ Welcome to ChronoMate!" in caption
    assert "Your personal productivity companion." in caption
    assert "Plan your schedule" in caption
    assert "protect your focus" in caption
    assert "organize your study materials" in caption
    assert "track your achievements" in caption
    assert "all directly inside Telegram." in caption
    assert "Choose where you want to start:" in caption


def test_welcome_media_tagline() -> None:
    assert WELCOME_TAGLINE == "PLAN • FOCUS • ACHIEVE"


def test_home_keyboard_exact_layout_and_real_buttons(monkeypatch) -> None:
    monkeypatch.setattr(keyboards, "mini_app_url", lambda: None)
    kb = home_keyboard()
    rows = _labels(kb)
    assert rows[0] == ["📅 Plan", "🎯 Focus"]
    assert rows[1] == ["📈 Achieve", "📚 Library"]
    assert rows[2] == ["⚙️ Settings & Help"]
    assert rows[3] == ["🚀 Open ChronoMate"]
    # every button is a real callback OR web_app button, never empty
    for row in kb.inline_keyboard:
        for b in row:
            assert b.callback_data or b.web_app or b.url


def test_home_keyboard_open_chronomate_webapp_when_configured(monkeypatch) -> None:
    monkeypatch.setattr(keyboards, "mini_app_url", lambda: "https://app.example.com")
    kb = home_keyboard()
    app_buttons = [b for row in kb.inline_keyboard for b in row if b.web_app]
    assert len(app_buttons) == 1
    assert app_buttons[0].web_app.url == "https://app.example.com"


# --------------------------------------------------------------------------
# category layouts (exact)
# --------------------------------------------------------------------------


def test_plan_center_layout() -> None:
    kb = category_keyboard("plan")
    assert _labels(kb) == [
        ["📆 Open Calendar", "➕ Add Task"],
        ["📝 Add Assignment", "⏰ Deadlines"],
        ["📁 Files & Folders", "📋 All Tasks"],
        ["⬅️ Main Menu"],
    ]
    assert CATEGORY_TITLES["plan"] == "📅 PLAN CENTER"
    assert "schedules, tasks, assignments, and deadlines" in CATEGORY_DESCRIPTIONS["plan"]


def test_focus_center_layout() -> None:
    kb = category_keyboard("focus")
    assert _labels(kb) == [
        ["▶️ Start Focus", "⏱ Timer"],
        ["🌱 My Habits", "📊 Focus History"],
        ["⬅️ Main Menu"],
    ]
    assert CATEGORY_TITLES["focus"] == "🎯 FOCUS CENTER"


def test_achievement_center_layout() -> None:
    kb = category_keyboard("achieve")
    assert _labels(kb) == [
        ["📊 My Statistics", "🏆 Achievements"],
        ["📅 Weekly Review", "📈 Progress"],
        ["⬅️ Main Menu"],
    ]
    assert CATEGORY_TITLES["achieve"] == "📈 ACHIEVEMENT CENTER"


def test_library_layout() -> None:
    kb = category_keyboard("library")
    assert _labels(kb) == [
        ["📁 My Files", "📂 Folders"],
        ["📝 My Notes", "📎 Upload File"],
        ["🔍 Search Library", "📚 Documents"],
        ["⬅️ Main Menu"],
    ]
    assert CATEGORY_TITLES["library"] == "📚 YOUR LIBRARY"


def test_settings_layout() -> None:
    kb = category_keyboard("settings")
    assert _labels(kb) == [
        ["👤 My Profile", "🔔 Notifications"],
        ["🌐 Language", "🎨 Appearance"],
        ["💾 Backup & Restore", "❓ Help"],
        ["⬅️ Main Menu"],
    ]
    assert CATEGORY_TITLES["settings"] == "⚙️ SETTINGS & SUPPORT"


def test_no_dead_buttons_in_categories() -> None:
    handled_hub = hubs.HANDLED_HUB_CALLBACKS
    for name in ("plan", "focus", "achieve", "library", "settings"):
        for row in category_keyboard(name).inline_keyboard:
            for b in row:
                assert b.callback_data or b.web_app or b.url
                if b.callback_data and b.callback_data.startswith("hub:"):
                    assert (
                        b.callback_data in handled_hub or b.callback_data == keyboards.CB_HUB_MAIN
                    )


def test_category_card_text() -> None:
    card = category_card_text("plan")
    assert "<b>📅 PLAN CENTER</b>" in card
    assert CATEGORY_DESCRIPTIONS["plan"] in card


# --------------------------------------------------------------------------
# safe editing (editMessageText / editMessageCaption / answerCallbackQuery)
# --------------------------------------------------------------------------


async def test_safe_edit_text_message() -> None:
    msg = SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock())
    ok = await safe_edit_message(msg, "hello", None)
    assert ok is True
    msg.edit_text.assert_awaited_once()


async def test_safe_edit_photo_message_edits_caption() -> None:
    async def edit_text(*a, **k):
        raise RuntimeError("no text in message to edit")

    msg = SimpleNamespace(edit_text=edit_text, edit_caption=AsyncMock(), answer=AsyncMock())
    ok = await safe_edit_message(msg, "cap", None)
    assert ok is True
    msg.edit_caption.assert_awaited_once()


async def test_safe_edit_falls_back_to_new_message() -> None:
    async def boom(*a, **k):
        raise RuntimeError("can't edit")

    msg = SimpleNamespace(edit_text=boom, edit_caption=boom, answer=AsyncMock())
    ok = await safe_edit_message(msg, "x", None)
    assert ok is True
    msg.answer.assert_awaited_once()


async def test_safe_edit_answers_callback_once() -> None:
    msg = SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock())
    cb = SimpleNamespace(message=msg, answer=AsyncMock())
    await safe_edit(cb, "hi", None)
    cb.answer.assert_awaited_once()


# --------------------------------------------------------------------------
# callback safety
# --------------------------------------------------------------------------


def test_invalid_callback_data_detection() -> None:
    assert callback_guard.is_valid_callback_data("hub:plan")
    assert not callback_guard.is_valid_callback_data("")
    assert not callback_guard.is_valid_callback_data(None)
    assert not callback_guard.is_valid_callback_data("   ")
    assert not callback_guard.is_valid_callback_data("x" * 100)
    assert not callback_guard.is_valid_callback_data("hub:\x00plan")


async def test_unknown_callback_answered_safely() -> None:
    cb = SimpleNamespace(
        data="not-a-real-action",
        from_user=SimpleNamespace(id=1),
        answer=AsyncMock(),
    )
    await callback_guard.on_unknown_callback(cb)
    cb.answer.assert_awaited_once()


# --------------------------------------------------------------------------
# duplicate callback processing
# --------------------------------------------------------------------------


async def test_deduplicate_callback_middleware() -> None:
    mw = DeduplicateCallbackMiddleware()
    calls = []

    async def handler(event, data):
        calls.append(event.id)
        return "ok"

    # make a real CallbackQuery
    from aiogram.types import CallbackQuery, User

    real = CallbackQuery(
        id="cbq-1",
        from_user=User(id=1, is_bot=False, first_name="A"),
        chat_instance="ci",
        message=None,
        data="hub:plan",
    )
    r1 = await mw(handler, real, {})
    r2 = await mw(handler, real, {})
    assert r1 == "ok"
    assert r2 is None
    assert calls == ["cbq-1"]
    assert calls.count("cbq-1") == 1


# --------------------------------------------------------------------------
# /start sends real photo + inline keyboard
# --------------------------------------------------------------------------


async def test_cmd_start_sends_photo_with_inline_keyboard(monkeypatch) -> None:
    from app.bot.handlers import commands

    class FakeSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    class FakeService:
        def __init__(self, db, settings):
            pass

        async def get_or_create_user(self, **kwargs):
            return SimpleNamespace(onboarding_completed=False)

    sent = {}

    async def fake_send_visual_message(message, name, *, caption, keyboard):
        sent["name"] = name
        sent["caption"] = caption
        sent["keyboard"] = keyboard

    monkeypatch.setattr(commands, "AsyncSessionLocal", lambda: FakeSession())
    monkeypatch.setattr(commands, "BotService", FakeService)
    monkeypatch.setattr(commands, "send_visual_message", fake_send_visual_message)

    message = SimpleNamespace(
        from_user=SimpleNamespace(id=1, username="u", first_name="Ada", last_name="L"),
    )
    await commands.cmd_start(message)

    assert sent["name"] == "welcome"
    assert sent["caption"] == WELCOME_CAPTION
    kb = sent["keyboard"]
    assert _labels(kb)[0] == ["📅 Plan", "🎯 Focus"]


# --------------------------------------------------------------------------
# working backend wiring for new callbacks
# --------------------------------------------------------------------------


def _fake_db_session(user):
    class FakeSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    return lambda: FakeSession()


def _cb(data: str):
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=1, username="u", first_name="A", last_name="B"),
        message=SimpleNamespace(
            edit_text=AsyncMock(),
            edit_caption=AsyncMock(),
            answer=AsyncMock(),
        ),
        answer=AsyncMock(),
    )


async def test_hub_open_app_fallback(monkeypatch) -> None:
    monkeypatch.setattr(hubs, "mini_app_url", lambda: None)
    cb = _cb(keyboards.CB_HUB_OPEN_APP)
    await hubs.on_hub_open_app(cb)
    cb.answer.assert_awaited_once()
    cb.message.edit_text.assert_awaited_once()


@pytest.mark.parametrize("name", ["plan", "focus", "achieve", "library", "settings"])
def test_category_keyboards_have_main_menu(name: str) -> None:
    flat = [b for row in category_keyboard(name).inline_keyboard for b in row]
    assert any(b.callback_data == keyboards.CB_HUB_MAIN for b in flat)

"""Tests for the chat-first premium Telegram menu navigation."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import keyboards
from app.bot.formatting import CATEGORY_DESCRIPTIONS, category_card_text, welcome_text
from app.bot.handlers import hubs
from app.bot.keyboards import (
    CB_DATE_TODAY,
    CB_FOCUS_START,
    CB_HUB_ACHIEVE,
    CB_HUB_FOCUS,
    CB_HUB_HELP,
    CB_HUB_LIBRARY,
    CB_HUB_MAIN,
    CB_HUB_PLAN,
    CB_HUB_SETTINGS,
    CB_MENU_FILES,
    CB_SETTINGS_GCAL,
    CB_SETTINGS_TZ,
    HUB_CARD_CALLBACKS,
    category_keyboard,
    home_keyboard,
    main_menu_keyboard,
)

CARD_HANDLERS = {
    CB_HUB_PLAN: (hubs.on_hub_plan, "plan"),
    CB_HUB_FOCUS: (hubs.on_hub_focus, "focus"),
    CB_HUB_ACHIEVE: (hubs.on_hub_achieve, "achieve"),
    CB_HUB_LIBRARY: (hubs.on_hub_library, "library"),
    CB_HUB_SETTINGS: (hubs.on_hub_settings, "settings"),
}

HOME_CALLBACKS = (
    CB_HUB_PLAN,
    CB_HUB_FOCUS,
    CB_HUB_ACHIEVE,
    CB_HUB_LIBRARY,
    CB_HUB_SETTINGS,
)

KNOWN_NON_HUB_CALLBACKS = {
    CB_DATE_TODAY,
    f"{CB_FOCUS_START}|none",
    CB_SETTINGS_TZ,
    CB_SETTINGS_GCAL,
    CB_MENU_FILES,
}


def _buttons(markup) -> list:
    return [button for row in markup.inline_keyboard for button in row]


def _callback(data: str, *, with_user: bool = True) -> SimpleNamespace:
    user = (
        SimpleNamespace(
            id=123,
            username="premium_user",
            first_name="Ada",
            last_name="Lovelace",
        )
        if with_user
        else None
    )
    return SimpleNamespace(
        data=data,
        from_user=user,
        message=SimpleNamespace(edit_text=AsyncMock()),
        answer=AsyncMock(),
    )


def test_home_keyboard_is_chat_first_and_webapp_is_optional(monkeypatch) -> None:
    monkeypatch.setattr(keyboards, "mini_app_url", lambda: None)
    buttons = _buttons(home_keyboard())
    hub_buttons = [button.callback_data for button in buttons if button.callback_data]
    # The 5 categories + a working 🚀 Open ChronoMate fallback (never a dead button).
    assert hub_buttons[:5] == list(HOME_CALLBACKS)
    assert hub_buttons[-1] == keyboards.CB_HUB_OPEN_APP
    assert len(home_keyboard().inline_keyboard) == 4
    assert all(button.web_app is None for button in buttons)
    assert main_menu_keyboard().inline_keyboard == home_keyboard().inline_keyboard

    monkeypatch.setattr(keyboards, "mini_app_url", lambda: "https://app.example.com/chrono")
    buttons = _buttons(home_keyboard())
    hub_buttons = [button for button in buttons if button.callback_data]
    app_buttons = [button for button in buttons if button.web_app]
    assert [button.callback_data for button in hub_buttons] == list(HOME_CALLBACKS)
    assert len(app_buttons) == 1
    assert app_buttons[0].text == "🚀 Open ChronoMate"
    assert app_buttons[0].web_app.url == "https://app.example.com/chrono"
    assert len(home_keyboard().inline_keyboard) == 4


def test_category_keyboards_have_no_duplicate_or_dead_hub_actions() -> None:
    for name in ("plan", "focus", "achieve", "library", "settings", "help"):
        callbacks = [button.callback_data for button in _buttons(category_keyboard(name))]
        assert callbacks, name
        assert len(callbacks) == len(set(callbacks)), name
        for data in callbacks:
            if data.startswith("hub:"):
                assert data in hubs.HANDLED_HUB_CALLBACKS, (name, data)
            else:
                assert data in KNOWN_NON_HUB_CALLBACKS, (name, data)
        assert CB_HUB_MAIN in callbacks, name

    for data in HUB_CARD_CALLBACKS:
        assert data in hubs.HANDLED_HUB_CALLBACKS
    assert len(hubs.HANDLED_HUB_CALLBACKS) == len(set(hubs.HANDLED_HUB_CALLBACKS))


def test_welcome_and_category_cards_are_branded_and_escaped() -> None:
    text = welcome_text("Ada <student>", app_configured=True, onboarding=True)
    assert "✨ Welcome to ChronoMate!" in text
    assert "Your personal productivity companion." in text
    assert "all directly inside Telegram." in text
    assert "Choose where you want to start:" in text
    assert "Ada <student>" not in text

    card = category_card_text("plan")
    assert "<b>📅 PLAN CENTER</b>" in card
    assert CATEGORY_DESCRIPTIONS["plan"] in card

    # dynamic info is appended when provided
    card_with_info = category_card_text("plan", extra="📊 live")
    assert "📊 live" in card_with_info


@pytest.mark.parametrize("data", list(CARD_HANDLERS))
async def test_hub_callbacks_render_matching_card_and_keyboard(data: str) -> None:
    handler, expected_name = CARD_HANDLERS[data]
    callback = _callback(data)

    await handler(callback)

    callback.answer.assert_awaited_once()
    call = callback.message.edit_text.await_args
    # base card always rendered; live dynamic info may be appended
    assert call.args[0].startswith(category_card_text(expected_name))
    assert [button.callback_data for button in _buttons(call.kwargs["reply_markup"])] == [
        button.callback_data for button in _buttons(category_keyboard(expected_name))
    ]


async def test_main_and_help_hubs_render_expected_text(monkeypatch) -> None:
    monkeypatch.setattr(hubs, "mini_app_url", lambda: None)
    monkeypatch.setattr(keyboards, "mini_app_url", lambda: None)

    main_callback = _callback(CB_HUB_MAIN)
    await hubs.on_hub_main(main_callback)
    main_call = main_callback.message.edit_text.await_args
    assert main_call.args[0] == welcome_text("Ada", app_configured=False)
    assert main_call.kwargs["reply_markup"].inline_keyboard == home_keyboard().inline_keyboard

    help_callback = _callback(CB_HUB_HELP)
    await hubs.on_hub_help(help_callback)
    help_call = help_callback.message.edit_text.await_args
    assert "<b>ChronoMate</b>" in help_call.args[0]
    assert "/today" in help_call.args[0]
    assert CB_HUB_MAIN in [b.callback_data for b in _buttons(help_call.kwargs["reply_markup"])]


async def test_hub_callbacks_ignore_updates_without_user() -> None:
    for data, handler, _ in (
        (CB_HUB_PLAN, hubs.on_hub_plan, None),
        (CB_HUB_MAIN, hubs.on_hub_main, None),
        (CB_HUB_HELP, hubs.on_hub_help, None),
    ):
        callback = _callback(data, with_user=False)
        await handler(callback)
        callback.answer.assert_awaited_once()
        callback.message.edit_text.assert_not_awaited()


async def test_hub_add_uses_existing_smart_capture_fsm(monkeypatch) -> None:
    class FakeSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    class FakeService:
        def __init__(self, db, settings) -> None:
            self.db = db
            self.settings = settings

        async def get_or_create_user(self, **kwargs):
            return SimpleNamespace(timezone="UTC")

    monkeypatch.setattr(hubs, "AsyncSessionLocal", lambda: FakeSession())
    monkeypatch.setattr(hubs, "BotService", FakeService)

    state = SimpleNamespace(set_state=AsyncMock(), update_data=AsyncMock())
    callback = _callback("hub:add:task")
    await hubs.on_hub_add(callback, state)

    state.set_state.assert_awaited_once_with("capture_edit")
    captured = state.update_data.await_args.kwargs
    assert captured["forced_item_type"] == "task"
    assert captured["draft"]["item_type"] == "task"
    assert captured["draft"]["timezone"] == "UTC"
    assert captured["file"] is None
    assert callback.message.edit_text.await_args.args[0].startswith("<b>Add task</b>")
    callback.answer.assert_awaited_once()

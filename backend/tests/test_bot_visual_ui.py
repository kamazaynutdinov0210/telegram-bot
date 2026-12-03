"""Verify the visual Telegram message system is really wired (real assets, media API)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.bot import ui
from app.bot.keyboards import home_keyboard
from app.bot.ui import ASSETS_DIR, asset_path, send_visual_message, show_visual_card

REQUIRED_ASSETS = [
    "chronomate_welcome.png",
    "chronomate_plan.png",
    "chronomate_focus.png",
    "chronomate_achieve.png",
    "chronomate_library.png",
]


@pytest.mark.parametrize("filename", REQUIRED_ASSETS)
def test_required_asset_exists_and_is_real(filename: str) -> None:
    path = ASSETS_DIR / filename
    assert path.is_file(), filename
    assert path.stat().st_size > 1000, filename  # real image bytes, not a placeholder
    with open(path, "rb") as fh:
        assert fh.read(8) == b"\x89PNG\r\n\x1a\n", filename  # PNG magic


def test_asset_path_resolves_known_and_falls_back() -> None:
    assert asset_path("welcome").name == "chronomate_welcome_premium.png"  # type: ignore[union-attr]
    assert asset_path("plan").name == "chronomate_plan.png"  # type: ignore[union-attr]
    assert asset_path("focus").name == "chronomate_focus.png"  # type: ignore[union-attr]
    assert asset_path("achieve").name == "chronomate_achieve.png"  # type: ignore[union-attr]
    assert asset_path("library").name == "chronomate_library.png"  # type: ignore[union-attr]
    assert asset_path("unknown") is not None  # falls back to welcome asset


def _message() -> SimpleNamespace:
    return SimpleNamespace(
        answer_photo=AsyncMock(),
        answer=AsyncMock(),
        edit_media=AsyncMock(),
        edit_text=AsyncMock(),
        edit_caption=AsyncMock(),
        answer_photo_kwargs=None,
    )


async def test_send_visual_message_uses_answer_photo() -> None:
    msg = _message()
    kb = home_keyboard()
    await send_visual_message(msg, "welcome", caption="<b>ChronoMate</b>", keyboard=kb)
    msg.answer_photo.assert_awaited_once()
    call = msg.answer_photo.await_args
    assert call.kwargs["caption"] == "<b>ChronoMate</b>"
    assert call.kwargs["reply_markup"] == kb
    assert call.kwargs["parse_mode"] == "HTML"
    msg.answer.assert_not_awaited()  # NOT a plain text message


async def test_send_visual_message_falls_back_to_text() -> None:
    msg = _message()
    msg.answer_photo.side_effect = RuntimeError("telegram rejected media")
    kb = home_keyboard()
    await send_visual_message(msg, "welcome", caption="hi", keyboard=kb)
    msg.answer.assert_awaited_once()


async def test_show_visual_card_edits_media_in_place() -> None:
    msg = _message()
    callback = SimpleNamespace(message=msg, answer=AsyncMock(), from_user=SimpleNamespace(id=1))
    await show_visual_card(callback, "plan")
    msg.edit_media.assert_awaited_once()  # category image swapped, not text
    media = msg.edit_media.await_args.kwargs["media"]
    assert getattr(media, "caption", "").find("PLAN CENTER") >= 0
    assert msg.edit_media.await_args.kwargs["reply_markup"] is not None
    callback.answer.assert_awaited_once()
    msg.edit_text.assert_not_awaited()


async def test_show_visual_card_sends_new_media_when_edit_fails() -> None:
    msg = _message()
    msg.edit_media.side_effect = RuntimeError("not a media message")
    callback = SimpleNamespace(message=msg, answer=AsyncMock(), from_user=SimpleNamespace(id=1))
    await show_visual_card(callback, "focus")
    msg.answer_photo.assert_awaited_once()
    callback.answer.assert_awaited_once()


async def test_show_visual_card_text_fallback_when_no_media(monkeypatch) -> None:
    monkeypatch.setattr(ui, "asset_path", lambda name: None)
    msg = SimpleNamespace(edit_text=AsyncMock(), answer=AsyncMock())
    callback = SimpleNamespace(message=msg, answer=AsyncMock(), from_user=SimpleNamespace(id=1))
    await show_visual_card(callback, "library")
    msg.edit_text.assert_awaited_once()
    callback.answer.assert_awaited_once()

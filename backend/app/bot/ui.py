"""Visual Telegram message system for ChronoMate.

Telegram does not let a bot recolor native keyboard buttons or paint custom
"cards", but it *does* let us send and edit media. This module sends/edits real
image messages with captions + inline keyboards, degrading gracefully to a
text-only card only if no asset exists or Telegram rejects the media call.
"""

from __future__ import annotations

from pathlib import Path

from aiogram.types import FSInputFile, InlineKeyboardMarkup, InputMediaPhoto

from app.bot.formatting import category_card_text
from app.bot.keyboards import category_keyboard

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

WELCOME_IMAGE = "chronomate_welcome.png"

CATEGORY_IMAGES: dict[str, str] = {
    "main": WELCOME_IMAGE,
    "welcome": WELCOME_IMAGE,
    "plan": "chronomate_plan.png",
    "focus": "chronomate_focus.png",
    "achieve": "chronomate_achieve.png",
    "library": "chronomate_library.png",
    "settings": "chronomate_settings.png",
    "help": "chronomate_settings.png",
}


def asset_path(name: str) -> Path | None:
    """Resolve a real asset file; None when it is missing."""
    image_name = CATEGORY_IMAGES.get(name, CATEGORY_IMAGES["welcome"])
    try:
        path = (ASSETS_DIR / image_name).resolve()
        if path.is_file():
            return path
    except OSError:
        return None
    return None


def _media(path: Path, caption: str) -> InputMediaPhoto:
    return InputMediaPhoto(media=FSInputFile(path), caption=caption, parse_mode="HTML")


async def send_visual_message(
    message,
    name: str,
    *,
    caption: str,
    keyboard: InlineKeyboardMarkup,
    image: Path | None = None,
) -> None:
    """Send a new visual (photo) message; fall back to text if needed."""
    path = image or asset_path(name)
    if path is not None:
        try:
            await message.answer_photo(
                FSInputFile(path),
                caption=caption,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            return
        except Exception:  # noqa: BLE001 - fall back to text card
            pass
    await message.answer(caption, reply_markup=keyboard)


async def show_visual_card(
    callback,
    name: str,
    *,
    caption: str | None = None,
    keyboard: InlineKeyboardMarkup | None = None,
    image: Path | None = None,
    fallback_text: str | None = None,
) -> None:
    """Show a category visual card.

    Prefer editing the existing media message in place (`edit_message_media`);
    if that isn't possible, send a new media message; if no asset/Telegram
    rejects media, fall back to a safe text edit. Always answers the callback
    exactly once.
    """
    text = caption if caption is not None else category_card_text(name)
    kb = keyboard if keyboard is not None else category_keyboard(name)
    path = image or asset_path(name)
    msg = callback.message

    if path is not None and msg is not None:
        # 1) edit the current media message in place (clean navigation)
        edit_media = getattr(msg, "edit_media", None)
        if edit_media is not None:
            try:
                await edit_media(media=_media(path, text), reply_markup=kb)
                await callback.answer()
                return
            except Exception:  # noqa: BLE001 - try sending a new message
                pass
        # 2) send a new media message
        answer_photo = getattr(msg, "answer_photo", None)
        if answer_photo is not None:
            try:
                await answer_photo(
                    FSInputFile(path),
                    caption=text,
                    parse_mode="HTML",
                    reply_markup=kb,
                )
                await callback.answer()
                return
            except Exception:  # noqa: BLE001 - fall back to text
                pass

    # 3) safe text fallback
    try:
        await msg.edit_text(text, reply_markup=kb)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001 - message may be changed/deleted/media
        edit_caption = getattr(msg, "edit_caption", None)
        if edit_caption is not None:
            try:
                await edit_caption(text, reply_markup=kb, parse_mode="HTML")
                await callback.answer()
                return
            except Exception:  # noqa: BLE001
                pass
        try:
            await msg.answer(fallback_text or text, reply_markup=kb)  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001
            pass
    await callback.answer()


__all__ = [
    "ASSETS_DIR",
    "WELCOME_IMAGE",
    "CATEGORY_IMAGES",
    "asset_path",
    "send_visual_message",
    "show_visual_card",
]

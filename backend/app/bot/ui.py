"""Visual Telegram message system for ChronoMate.

Telegram does not let a bot recolor native keyboard buttons or paint custom
"cards", but it *does* let us send and edit media. This module sends/edits real
image messages with captions + inline keyboards, degrading gracefully to a
text-only card only if no asset exists or Telegram rejects the media call.
"""

from __future__ import annotations

import logging
from pathlib import Path

from aiogram.types import FSInputFile, InlineKeyboardMarkup, InputMediaPhoto

from app.bot.formatting import category_card_text
from app.bot.keyboards import category_keyboard

logger = logging.getLogger("chronomate.bot.ui")

# Telegram hard limits (Bot API).
TELEGRAM_TEXT_LIMIT = 4096
TELEGRAM_CAPTION_LIMIT = 1024

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

WELCOME_IMAGE = "chronomate_welcome_premium.png"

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
    return InputMediaPhoto(
        media=FSInputFile(path), caption=fit(caption, TELEGRAM_CAPTION_LIMIT), parse_mode="HTML"
    )


def fit(text: str | None, limit: int) -> str:
    """Truncate text to a Telegram limit without breaking HTML badly."""
    if text is None:
        return ""
    text = str(text)
    if len(text) <= limit:
        return text
    # Leave room for a marker.
    cut = text[: max(0, limit - 1)]
    return cut + "…"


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
                caption=fit(caption, TELEGRAM_CAPTION_LIMIT),
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            return
        except Exception:  # noqa: BLE001 - fall back to text card
            logger.exception("sendPhoto failed; falling back to text card.")
    try:
        await message.answer(
            fit(caption, TELEGRAM_TEXT_LIMIT), reply_markup=keyboard, parse_mode="HTML"
        )
    except Exception:  # noqa: BLE001 - never let UI rendering crash a handler
        logger.exception("sendMessage fallback failed.")


async def send_visual_video(
    message,
    name: str,
    *,
    caption: str,
    keyboard: InlineKeyboardMarkup,
    video: Path | None = None,
    thumbnail: Path | None = None,
) -> None:
    """Send a short branded video message (sendVideo) with caption + inline keyboard.

    Falls back to :func:`send_visual_message` (photo) then plain text when the
    video asset is missing or Telegram rejects it. Real inline buttons are
    always preserved.
    """
    path = video or asset_path(name)
    if path is not None and str(path).lower().endswith((".mp4", ".mov", ".webm")):
        kwargs = {
            "caption": fit(caption, TELEGRAM_CAPTION_LIMIT),
            "parse_mode": "HTML",
            "reply_markup": keyboard,
        }
        if thumbnail is not None:
            kwargs["thumbnail"] = FSInputFile(thumbnail)
        try:
            await message.answer_video(FSInputFile(path), **kwargs)
            return
        except Exception:  # noqa: BLE001 - fall back to photo/text
            logger.exception("sendVideo failed; falling back to photo.")
    await send_visual_message(message, name, caption=caption, keyboard=keyboard)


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


async def safe_edit_message(
    msg,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
) -> bool:
    """Edit a text OR media message safely; fall back to a new message.

    Tries ``editMessageText``; on a media message falls back to
    ``editMessageCaption``; finally sends a new message. Tolerates stale,
    duplicate, deleted or unmodified messages. Returns True if the chat was
    updated somehow.
    """
    if msg is None:
        return False
    safe_text = fit(text, TELEGRAM_TEXT_LIMIT)
    # 1) editMessageText (plain text messages)
    try:
        await msg.edit_text(safe_text, reply_markup=keyboard, parse_mode="HTML")  # type: ignore[union-attr]
        return True
    except Exception:  # noqa: BLE001 - media message / unchanged / deleted
        pass
    # 2) editMessageCaption (photo/video messages)
    edit_caption = getattr(msg, "edit_caption", None)
    if edit_caption is not None:
        try:
            await edit_caption(
                fit(text, TELEGRAM_CAPTION_LIMIT), reply_markup=keyboard, parse_mode="HTML"
            )
            return True
        except Exception:  # noqa: BLE001 - unchanged / deleted / no caption
            pass
    # 3) last resort: send a new message (and clear stale keyboard)
    answer = getattr(msg, "answer", None)
    if answer is not None:
        try:
            await answer(safe_text, reply_markup=keyboard, parse_mode="HTML")
            return True
        except Exception:  # noqa: BLE001
            logger.exception("safe_edit_message: sendMessage fallback failed.")
    return False


async def safe_edit(
    callback,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
    *,
    answer: str | None = None,
) -> None:
    """Edit the triggering message safely and always answer the callback once."""
    await safe_edit_message(getattr(callback, "message", None), text, keyboard)
    try:
        await callback.answer(answer)
    except Exception:  # noqa: BLE001 - stale/already-answered callback
        pass


__all__ = [
    "ASSETS_DIR",
    "WELCOME_IMAGE",
    "CATEGORY_IMAGES",
    "TELEGRAM_TEXT_LIMIT",
    "TELEGRAM_CAPTION_LIMIT",
    "asset_path",
    "fit",
    "send_visual_message",
    "send_visual_video",
    "show_visual_card",
    "safe_edit_message",
    "safe_edit",
]

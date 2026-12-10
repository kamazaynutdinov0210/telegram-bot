"""File attachment handlers: uploads, forwards, and the attach-to-item flow."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.dispatcher import bot
from app.bot.keyboards import (
    CB_ATTACH_BACK_ITEM,
    CB_ATTACH_DELETE,
    CB_ATTACH_DOWNLOAD,
    CB_ATTACH_RENAME,
    CB_ATTACH_VIEW,
    CB_ITEM_ATTACH,
    attachment_action_keyboard,
    item_attachment_keyboard,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.core.security import sanitize_display_name
from app.db.session import AsyncSessionLocal
from app.models.user import User
from app.services.attachment_service import _PREVIEWABLE_EXTENSIONS

router = Router()
settings = get_settings()

FSM_ATTACHING = "attaching_file"  # state stores {"item_id": str}
FSM_RENAMING = "renaming_attachment"  # state stores {"attachment_id": str}


async def _download_telegram_file(message: Message) -> tuple[str, bytes, str | None, str | None]:
    """Download the document/photo from a message and return file data."""
    file_obj = None
    file_id = None
    unique_id = None
    filename = "attachment"

    if message.document:
        file_obj = message.document
        file_id = file_obj.file_id
        unique_id = file_obj.file_unique_id
        filename = file_obj.file_name or "document"
    elif message.photo:
        photo = message.photo[-1]  # largest size
        file_obj = photo
        file_id = file_obj.file_id
        unique_id = photo.file_unique_id
        filename = f"photo_{unique_id or 'img'}.jpg"

    if file_obj is None:
        raise ValueError("No document or photo found in message.")

    downloaded = await bot.download(file_obj)
    content = downloaded.read() if downloaded else b""
    return filename, content, file_id, unique_id


async def _attach_to_item(
    message: Message,
    svc: BotService,
    user: User,
    item_id: UUID | str,
    filename: str,
    content: bytes,
    file_id: str | None,
    unique_id: str | None,
):
    att = await svc.attach_telegram_file_to_item(
        user,
        UUID(item_id) if isinstance(item_id, str) else item_id,
        filename=filename,
        content=content,
        display_name=sanitize_display_name(Path(filename).name),
        telegram_file_id=file_id,
        telegram_file_unique_id=unique_id,
    )
    item = await svc.get_owned_item_or_none(user, att.item_id)
    text = (
        f"📎 Attached <b>{escape_html(att.display_name)}</b> "
        f"({att.size_bytes / 1024:.1f} KB) to <b>{escape_html(item.title if item else 'item')}</b>."
    )
    await message.answer(text, reply_markup=item_attachment_keyboard(att.item_id))


def escape_html(text: str) -> str:
    from html import escape

    return escape(text)


@router.message(F.document | F.photo)
async def on_file_uploaded(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg:
        return
    try:
        filename, content, file_id, unique_id = await _download_telegram_file(message)
    except ValueError:
        await message.answer("❗ I couldn't read that file.")
        return

    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        data = await state.get_data()
        target_item_id = data.get("item_id") if data.get("attaching") else None

        if not target_item_id:
            # No explicit target: route into the Smart Capture Inbox so the
            # user reviews an editable draft before anything is created.
            from app.bot.handlers.capture import capture_document

            await capture_document(
                message,
                state,
                filename=filename,
                file_id=file_id,
                unique_id=unique_id,
            )
            return

        await _attach_to_item(
            message,
            svc,
            user,
            target_item_id,
            filename,
            content,
            file_id,
            unique_id,
        )


# ---------------------------------------------------------------------------
# "Attach file" from an item card -> enter attaching state
# ---------------------------------------------------------------------------
@router.callback_query(F.data.startswith(f"{CB_ITEM_ATTACH}|"))
async def on_attach_file(callback: CallbackQuery, state: FSMContext) -> None:
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    item_id = callback.data.split("|", 1)[1]
    await state.update_data(attaching=True, item_id=item_id)
    await state.set_state(FSM_ATTACHING)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "📤 Send me the document or photo you want to attach to this item.",
        reply_markup=None,
    )
    await callback.answer()


@router.message(F.state == FSM_ATTACHING)
async def on_attaching_file(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg:
        return
    if not (message.document or message.photo):
        await message.answer("❗ Please send a document or photo, or cancel.")
        return
    data = await state.get_data()
    item_id = data.get("item_id")
    if not item_id:
        await state.clear()
        await message.answer("❗ Attachment session expired. Use the item card again.")
        return

    try:
        filename, content, file_id, unique_id = await _download_telegram_file(message)
    except ValueError:
        await message.answer("❗ I couldn't read that file.")
        return

    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        await _attach_to_item(message, svc, user, item_id, filename, content, file_id, unique_id)
    await state.clear()


# ---------------------------------------------------------------------------
# Attachment action callbacks
# ---------------------------------------------------------------------------
async def _deliver_attachment(callback: CallbackQuery, *, preview: bool) -> None:
    """Stream an owned private attachment back to the user via Telegram.

    ``preview=True`` renders images as photos and labels the caption as a
    preview; downloads always send the stored document.
    """
    if not callback.data or not callback.from_user:
        await callback.answer()
        return
    try:
        attachment_id = UUID(callback.data.split("|", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("❗ Invalid attachment.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_user_by_telegram_id(callback.from_user.id)
        if not user:
            await callback.answer("❗ User not found.", show_alert=True)
            return
        att = await svc.attachments.repo.get_owned(user.id, attachment_id)
        if not att:
            await callback.answer("❗ Attachment not found.", show_alert=True)
            return
        from app.services.storage_service import PrivateFileStorage

        storage = PrivateFileStorage(settings.storage_root_path)
        try:
            path = storage.open_path(att.storage_key)
        except Exception:
            await callback.answer("❗ File unavailable on server.", show_alert=True)
            return
        caption = f"👁️ {att.display_name}" if preview else f"📎 {att.display_name}"
        is_image = att.mime_type.startswith("image/") or att.file_extension.lower() in {
            "png",
            "jpg",
            "jpeg",
            "webp",
        }
        if preview and is_image:
            if att.telegram_file_id:
                await callback.message.answer_photo(  # type: ignore[union-attr]
                    att.telegram_file_id, caption=caption
                )
            else:
                await callback.message.answer_photo(photo=path, caption=caption)  # type: ignore[union-attr]
        elif att.telegram_file_id:
            await callback.message.answer_document(  # type: ignore[union-attr]
                att.telegram_file_id, caption=caption
            )
        else:
            await callback.message.answer_document(document=path, caption=caption)  # type: ignore[union-attr]
    await callback.answer()


@router.callback_query(F.data.startswith(f"{CB_ATTACH_DOWNLOAD}|"))
async def on_attach_download(callback: CallbackQuery) -> None:
    await _deliver_attachment(callback, preview=False)


@router.callback_query(F.data.startswith(f"{CB_ATTACH_VIEW}|"))
async def on_attach_view(callback: CallbackQuery) -> None:
    await _deliver_attachment(callback, preview=True)


@router.callback_query(F.data.startswith(f"{CB_ATTACH_RENAME}|"))
async def on_attach_rename(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data or not callback.from_user:
        await callback.answer()
        return
    attachment_id = callback.data.split("|", 1)[1]
    await state.update_data(attachment_id=attachment_id)
    await state.set_state(FSM_RENAMING)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "✏️ Send the new display name for the attachment:",
    )
    await callback.answer()


@router.message(F.state == FSM_RENAMING)
async def on_renaming_attachment(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    data = await state.get_data()
    attachment_id = data.get("attachment_id")
    await state.clear()
    if not attachment_id:
        await message.answer("❗ Rename session expired.")
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_user_by_telegram_id(tg.id)
        if not user:
            await message.answer("❗ User not found.")
            return
        att = await svc.attachments.rename_attachment(user, UUID(attachment_id), message.text)
    await message.answer(
        f"✅ Renamed to <b>{att.display_name}</b>",
        reply_markup=attachment_action_keyboard(
            att.id,
            att.item_id,
            previewable=att.file_extension.lower() in _PREVIEWABLE_EXTENSIONS,
        ),
    )


@router.callback_query(F.data.startswith(f"{CB_ATTACH_DELETE}|"))
async def on_attach_delete(callback: CallbackQuery) -> None:
    if not callback.data or not callback.from_user:
        await callback.answer()
        return
    attachment_id = callback.data.split("|", 1)[1]
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_user_by_telegram_id(callback.from_user.id)
        if not user:
            await callback.answer("❗ User not found.", show_alert=True)
            return
        att = await svc.attachments.repo.get_owned(user.id, UUID(attachment_id))
        if not att:
            await callback.answer("❗ Attachment not found.", show_alert=True)
            return
        item_id = att.item_id
        await svc.attachments.delete_attachment(user, UUID(attachment_id))
    await callback.message.edit_text(  # type: ignore[union-attr]
        "🗑️ Attachment removed.",
        reply_markup=item_attachment_keyboard(item_id),
    )
    await callback.answer()


@router.callback_query(F.data == CB_ATTACH_BACK_ITEM)
async def on_attach_back_item(callback: CallbackQuery) -> None:
    # Handled generically by the item:view router below; kept for clarity.
    await callback.answer()


__all__ = ["router"]

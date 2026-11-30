"""Smart Capture Inbox Telegram handlers.

Plain text, announcements, forwards, and documents become an *editable draft*
that is only turned into a calendar item after explicit confirmation.
"""

from __future__ import annotations

from html import escape
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.dispatcher import bot, dp
from app.bot.keyboards import (
    CB_CAPTURE_CANCEL,
    CB_CAPTURE_CREATE,
    CB_CAPTURE_EDIT,
    CB_CAPTURE_PRIORITY,
    CB_CAPTURE_TYPE,
    capture_review_keyboard,
    item_card_keyboard,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.models.calendar_item import ItemType
from app.services.capture_service import CapturedDraft, CaptureService

router = Router()
settings = get_settings()

CAPTURE_REVIEW = "capture_review"
CAPTURE_EDIT = "capture_edit"
CAPTURE_CLARIFY = "capture_clarify"


def _source_reference(message: Message) -> str | None:
    if message.forward_from:
        user = message.forward_from
        name = user.username or f"{user.first_name or ''} {user.last_name or ''}".strip()
        return f"Forwarded from Telegram user {name}".strip()
    if message.forward_from_chat:
        return f"Forwarded from {message.forward_from_chat.title or 'a chat'}"
    if message.forward_sender_name:
        return f"Forwarded from {message.forward_sender_name}"
    return None


def _preview_text(draft: CapturedDraft, file_meta: dict[str, Any] | None) -> str:
    lines = [
        "📥 <b>Captured draft — not created yet</b>",
        "",
        f"<b>{escape(draft.title)}</b>",
        f"Type: {draft.item_type.value}  •  Priority: {draft.priority.value}",
    ]
    when = draft.due_at or draft.start_at
    if when:
        lines.append(f"When: {when:%a %d %b %H:%M} ({draft.timezone})")
    else:
        lines.append("When: <i>not specified</i>")
    if draft.course_name:
        lines.append(f"Course: {escape(draft.course_name)}")
    if draft.location:
        lines.append(f"Location: {escape(draft.location)}")
    if draft.source_reference:
        lines.append(f"Source: {escape(draft.source_reference)}")
    if draft.source_link:
        lines.append(f"Link: {escape(draft.source_link)}")
    if file_meta:
        lines.append(f"📎 File: {escape(str(file_meta.get('filename') or 'document'))}")
    if draft.source_excerpt:
        excerpt = escape(draft.source_excerpt)
        if len(excerpt) > 220:
            excerpt = excerpt[:220] + "…"
        lines.append(f"\n<i>Excerpt: {excerpt}</i>")
    lines.append(f"\nConfidence: {draft.confidence:.0%}")
    if draft.clarification:
        lines.append(f"\n❓ {escape(draft.clarification)}")
    return "\n".join(lines)


async def _show_review(target, draft: CapturedDraft, file_meta: dict[str, Any] | None) -> None:
    keyboard = capture_review_keyboard(source_link=draft.source_link)
    if hasattr(target, "edit_text"):
        await target.edit_text(_preview_text(draft, file_meta), reply_markup=keyboard)  # type: ignore[union-attr]
    else:
        await target.answer(_preview_text(draft, file_meta), reply_markup=keyboard)


async def _user_timezone(telegram_id: int) -> str:
    from app.repositories.user_repo import UserRepository

    async with AsyncSessionLocal() as db:
        user = await UserRepository(db).get_by_telegram_id(telegram_id)
        return user.timezone if user else "UTC"


# --------------------------------------------------------------- text capture
@router.message(F.text & ~F.text.startswith("/"))
async def on_capture_text(message: Message, state: FSMContext) -> None:
    current = await state.get_state()
    if current in (CAPTURE_EDIT, CAPTURE_CLARIFY):
        return  # dedicated handlers own these states
    if current and current != CAPTURE_REVIEW:
        return  # another flow owns this state (e.g. /new, edit, attach)

    text = (message.text or "").strip()
    if not text:
        return

    data = await state.get_data()
    source_ref = (
        data.get("source_reference")
        if current == CAPTURE_REVIEW
        else _source_reference(message)
    )

    if current == CAPTURE_REVIEW:
        # Plain text while reviewing is treated as a replacement capture.
        draft = CaptureService.extract(
            text,
            tz_name=data.get("timezone") or await _user_timezone(message.from_user.id),
            source_reference=source_ref,
        )
    else:
        draft = CaptureService.extract(
            text,
            tz_name=await _user_timezone(message.from_user.id),
            source_reference=source_ref,
        )

    await state.set_state(CAPTURE_REVIEW)
    await state.update_data(
        draft=draft.to_dict(),
        file=data.get("file") if current == CAPTURE_REVIEW else None,
        source_reference=source_ref,
        timezone=draft.timezone,
    )
    await _show_review(message, draft, data.get("file") if current == CAPTURE_REVIEW else None)


# --------------------------------------------------------- document capture
async def capture_document(
    message: Message,
    state: FSMContext,
    *,
    filename: str,
    file_id: str | None,
    unique_id: str | None,
) -> None:
    """Start a capture draft from a document that has no explicit target item."""
    current = await state.get_state()
    if current and current != CAPTURE_REVIEW:
        return

    caption = (message.caption or "").strip()
    source_ref = _source_reference(message)
    draft = CaptureService.extract(
        caption or f"Attached file: {filename}",
        tz_name=await _user_timezone(message.from_user.id),
        source_reference=source_ref,
    )
    draft.description = caption or f"Attached file: {filename}"
    file_meta = {
        "filename": filename,
        "file_id": file_id,
        "unique_id": unique_id,
    }
    await state.set_state(CAPTURE_REVIEW)
    await state.update_data(
        draft=draft.to_dict(),
        file=file_meta,
        source_reference=source_ref,
        timezone=draft.timezone,
    )
    await _show_review(message, draft, file_meta)


# ------------------------------------------------------------- edit / clarify
@router.callback_query(F.data == CB_CAPTURE_EDIT)
async def on_edit(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CAPTURE_EDIT)
    await callback.message.edit_text(  # type: ignore[union-attr]
        "✏️ Send the corrected text. I'll re-extract the fields and show the draft again."
    )
    await callback.answer()


@router.message(F.state == CAPTURE_EDIT)
async def on_edit_text(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    draft = CapturedDraft.from_dict(data["draft"])
    new_draft = CaptureService.extract(
        (message.text or "").strip(),
        tz_name=draft.timezone,
        source_reference=draft.source_reference,
    )
    forced_type = data.get("forced_item_type")
    if forced_type:
        try:
            new_draft.item_type = ItemType(forced_type)
        except ValueError:
            pass
    # Keep the staged file across text edits.
    await state.set_state(CAPTURE_REVIEW)
    await state.update_data(draft=new_draft.to_dict())
    await _show_review(message, new_draft, data.get("file"))


@router.callback_query(F.data == CB_CAPTURE_TYPE)
async def on_cycle_type(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    draft = CaptureService.cycle_type(CapturedDraft.from_dict(data["draft"]))
    await state.update_data(draft=draft.to_dict())
    await _show_review(callback.message, draft, data.get("file"))  # type: ignore[arg-type]
    await callback.answer(f"Type: {draft.item_type.value}")


@router.callback_query(F.data == CB_CAPTURE_PRIORITY)
async def on_cycle_priority(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    draft = CaptureService.cycle_priority(CapturedDraft.from_dict(data["draft"]))
    await state.update_data(draft=draft.to_dict())
    await _show_review(callback.message, draft, data.get("file"))  # type: ignore[arg-type]
    await callback.answer(f"Priority: {draft.priority.value}")


@router.callback_query(F.data == CB_CAPTURE_CANCEL)
async def on_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("🗑️ Capture discarded — nothing was created.")  # type: ignore[union-attr]
    await callback.answer()


# ---------------------------------------------------------------- confirm
@router.callback_query(F.data == CB_CAPTURE_CREATE)
async def on_create(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    draft = CapturedDraft.from_dict(data["draft"])
    file_meta = data.get("file")

    if draft.clarification:
        await state.set_state(CAPTURE_CLARIFY)
        from app.bot.keyboards import capture_review_keyboard as _kb

        await callback.message.edit_text(  # type: ignore[union-attr]
            f"❓ {escape(draft.clarification)}\n\nReply with the date/time, or cancel.",
            reply_markup=_kb(),
        )
        await callback.answer()
        return

    tg = callback.from_user
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        file_bytes: bytes | None = None
        if file_meta and file_meta.get("file_id"):
            try:
                downloaded = await bot.download(file_meta["file_id"])
                file_bytes = downloaded.read() if downloaded else None
            except Exception:  # noqa: BLE001 - item still created
                file_bytes = None
        item, attach_error = await svc.create_from_capture(
            user,
            draft,
            file_bytes=file_bytes,
            filename=file_meta.get("filename") if file_meta else None,
            telegram_file_id=file_meta.get("file_id") if file_meta else None,
            telegram_file_unique_id=file_meta.get("unique_id") if file_meta else None,
        )

    await state.clear()
    text = f"✅ Created <b>{escape(item.title)}</b>."
    if attach_error:
        text += f"\n⚠️ File could not be attached: {escape(attach_error)}"
    await callback.message.edit_text(  # type: ignore[union-attr]
        text,
        reply_markup=item_card_keyboard(item.id),
    )
    await callback.answer("Item created!")


@router.message(F.state == CAPTURE_CLARIFY)
async def on_clarify(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    draft = CapturedDraft.from_dict(data["draft"])
    draft = CaptureService.apply_clarification(
        draft,
        (message.text or "").strip(),
        tz_name=draft.timezone,
    )
    await state.set_state(CAPTURE_REVIEW)
    await state.update_data(draft=draft.to_dict())
    await _show_review(message, draft, data.get("file"))


dp.include_router(router)

__all__ = ["router", "capture_document", "CAPTURE_REVIEW", "CAPTURE_EDIT", "CAPTURE_CLARIFY"]

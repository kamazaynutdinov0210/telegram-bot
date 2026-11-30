"""Deadline intelligence command and dismissal callbacks."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder, InlineKeyboardMarkup

from app.bot.dispatcher import dp
from app.bot.keyboards import CB_DEADLINE_DISMISS, main_menu_keyboard
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


def _severity_icon(severity: str) -> str:
    return {"critical": "🔴", "warning": "🟠", "info": "🔵"}.get(severity, "⚪")


def build_deadline_report(analysis) -> tuple[str, InlineKeyboardMarkup]:
    """Build the shared text + keyboard for the deadline report."""
    if not analysis.warnings:
        text = "✅ <b>Deadline check</b>\n\nNothing needs attention right now."
        return text, main_menu_keyboard()

    lines = [
        "<b>📊 Deadline intelligence</b>",
        f"Overdue: {analysis.overdue} • Upcoming: {analysis.upcoming} "
        f"• Clusters: {analysis.clusters}",
        "",
    ]
    kb = InlineKeyboardBuilder()
    for w in analysis.warnings[:8]:
        lines.append(f"{_severity_icon(w.severity)} <b>{escape(w.title)}</b>")
        lines.append(f"   {escape(w.message)}")
        if w.suggestions:
            lines.append(f"   💡 {escape(w.suggestions[0])}")
        kb.button(
            text=f"🙈 Dismiss: {w.title[:20]}",
            callback_data=f"{CB_DEADLINE_DISMISS}|{w.id}",
        )
    kb.button(text="🔙 Main menu", callback_data="menu:main")
    kb.adjust(1)
    return "\n".join(lines), kb.as_markup()


def _build_report(analysis) -> tuple[str, InlineKeyboardMarkup]:
    """Backwards-compatible alias for the shared report builder."""
    return build_deadline_report(analysis)


async def _analysis_for(tg) -> tuple[str, InlineKeyboardMarkup]:
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=getattr(tg, "username", None),
            first_name=getattr(tg, "first_name", None),
            last_name=getattr(tg, "last_name", None),
        )
        analysis = await svc.get_deadline_analysis(user)
    return _build_report(analysis)


@router.message(F.text == "/deadlines")
async def cmd_deadlines(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    text, kb = await _analysis_for(tg)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith(f"{CB_DEADLINE_DISMISS}|"))
async def on_dismiss(callback: CallbackQuery) -> None:
    tg = callback.from_user
    if not tg or not callback.data:
        await callback.answer()
        return
    warning_id = callback.data.split("|", 1)[1]
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        try:
            await svc.dismiss_deadline_warning(user, warning_id)
        except Exception:  # noqa: BLE001 - 404 if stale/foreign warning
            await callback.answer("⚠️ Warning already dismissed.", show_alert=False)
            return

    text, kb = await _analysis_for(tg)
    try:
        await callback.message.edit_text(text, reply_markup=kb)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001 - stale/duplicate press
        pass
    await callback.answer("Warning dismissed")


dp.include_router(router)

__all__ = ["router", "build_deadline_report"]

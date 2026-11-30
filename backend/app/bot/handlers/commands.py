"""Command handlers: /start, /help, /today, /date, /new, /items, /settings."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import UUID

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from app.bot.dispatcher import dp
from app.bot.formatting import help_text, welcome_text
from app.bot.keyboards import (
    home_keyboard,
    main_menu_keyboard,
    mini_app_url,
    quick_add_confirm_keyboard,
    settings_keyboard,
    welcome_app_keyboard,
)
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


# ---------------------------------------------------------------------------
# Helper: per-handler DB session + BotService
# ---------------------------------------------------------------------------
async def _get_or_create_user(svc: BotService, tg_id: int, tg_user):
    return await svc.get_or_create_user(
        telegram_id=tg_id,
        username=getattr(tg_user, "username", None),
        first_name=getattr(tg_user, "first_name", None),
        last_name=getattr(tg_user, "last_name", None),
    )


# ---------------------------------------------------------------------------
# /start
# ---------------------------------------------------------------------------
def _welcome_image() -> FSInputFile | None:
    """Locate the custom welcome illustration; None when it's unavailable."""
    candidates: list[Path] = []
    configured = (settings.TELEGRAM_WELCOME_IMAGE or "").strip()
    if configured:
        candidates.append(Path(configured).expanduser())
    # Bundled asset shipped inside the package; never an inaccessible hardcode.
    bundled = Path(__file__).resolve().parent.parent.parent / "assets" / "welcome.png"
    candidates.append(bundled)
    for path in candidates:
        try:
            if path.is_file():
                return FSInputFile(path)
        except OSError:
            continue
    return None


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await _get_or_create_user(svc, tg.id, tg)
    caption = welcome_text(
        tg.first_name,
        app_configured=mini_app_url() is not None,
        onboarding=user is not None and not user.onboarding_completed,
    )
    keyboard = home_keyboard()
    image = _welcome_image()
    if image is not None:
        try:
            await message.answer_photo(image, caption=caption, reply_markup=keyboard)
            return
        except Exception:  # noqa: BLE001 - fall back to a text welcome card
            pass
    await message.answer(caption, reply_markup=keyboard)


@router.message(Command("menu"))
async def cmd_menu(message: Message) -> None:
    await message.answer(
        welcome_text(
            message.from_user.first_name if message.from_user else None,
            app_configured=mini_app_url() is not None,
        ),
        reply_markup=home_keyboard(),
    )


# ---------------------------------------------------------------------------
# /help
# ---------------------------------------------------------------------------
@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(help_text(), reply_markup=main_menu_keyboard())


# ---------------------------------------------------------------------------
# /app — open the Mini App inside Telegram
# ---------------------------------------------------------------------------
@router.message(Command("app"))
async def cmd_app(message: Message) -> None:
    keyboard = welcome_app_keyboard()
    if keyboard is None:
        await message.answer(
            "The Mini App isn't configured yet. Set TELEGRAM_MINI_APP_URL to "
            "a public HTTPS URL and restart the bot.\n\n"
            "All categories still work here in chat — use the menu below.",
            reply_markup=home_keyboard(),
        )
        return
    await message.answer(
        "Tap the button below to open ChronoMate inside Telegram.",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# /today
# ---------------------------------------------------------------------------
@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        text, kb = await svc.get_date_detail_text(user, date.today())
    await message.answer(text, reply_markup=kb)


# ---------------------------------------------------------------------------
# /date YYYY-MM-DD
# ---------------------------------------------------------------------------
@router.message(Command("date"))
async def cmd_date(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    args = message.text.split(maxsplit=1) if message.text else []
    target = date.today()
    if len(args) == 2:
        try:
            target = date.fromisoformat(args[1].strip())
        except ValueError:
            await message.answer(
                "❗ Please use the format: /date YYYY-MM-DD (e.g. /date 2026-12-01)",
                reply_markup=main_menu_keyboard(),
            )
            return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        text, kb = await svc.get_date_detail_text(user, target)
    await message.answer(text, reply_markup=kb)


# ---------------------------------------------------------------------------
# /new  (quick add via natural language)
# ---------------------------------------------------------------------------
@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg:
        return
    args = message.text.split(maxsplit=1) if message.text else []
    if len(args) == 2 and args[1].strip():
        await _process_quick_add(message, state, args[1].strip(), tg.id)
        return
    await state.set_state("creating_item")
    await message.answer(
        "📝 Tell me about your event or assignment in plain language.\n\n"
        "Examples:\n"
        "• <i>CS301 Lab Report due Friday 5pm high priority</i>\n"
        "• <i>Study group 2026-12-10 10am - 12pm #CS101</i>\n"
        "• <i>Read chapter 4 today urgent</i>",
    )


async def _process_quick_add(
    message: Message,
    state: FSMContext,
    text: str,
    telegram_id: int,
) -> None:
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(telegram_id=telegram_id)
        try:
            item, confidence = await svc.create_item_from_nlp(user, text)
        except Exception as exc:  # noqa: BLE001
            await message.answer(f"❗ I couldn't parse that: {exc}")
            return
    await state.update_data(
        creating_item_id=str(item.id),
        creating_item_title=item.title,
    )
    await state.set_state("quick_add_confirm")
    due = f"Due: {item.due_at:%d %b %H:%M}" if item.due_at else ""
    starts = f"Starts: {item.start_at:%d %b %H:%M}" if item.start_at else ""
    await message.answer(
        f"✅ Parsed ({confidence:.0%} confidence): <b>{item.title}</b>\n"
        f"Type: {item.item_type.value}  •  Priority: {item.priority.value}\n"
        f"{starts} {due}".strip() + "\n\nCreate this item?",
        reply_markup=quick_add_confirm_keyboard(item.title),
    )


# ---------------------------------------------------------------------------
# Free-text message when in creating_item state
# ---------------------------------------------------------------------------
@router.message(F.state == "creating_item")
async def on_creating_item_text(message: Message, state: FSMContext) -> None:
    tg = message.from_user
    if not tg or not message.text:
        return
    await _process_quick_add(message, state, message.text, tg.id)


# ---------------------------------------------------------------------------
# Quick-add confirmation callbacks
# ---------------------------------------------------------------------------
@router.callback_query(F.data == "quick:add:confirm")
async def on_quick_add_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    item_id = data.get("creating_item_id")
    tg = callback.from_user
    await state.clear()
    if not item_id or not tg:
        await callback.answer("❗ Nothing to confirm.", show_alert=True)
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        item = await svc.get_owned_item_or_none(
            await svc.get_user_by_telegram_id(tg.id), UUID(item_id)
        )
    if not item:
        await callback.message.edit_text("❗ Item not found.")  # type: ignore[union-attr]
        await callback.answer()
        return
    await callback.message.edit_text(  # type: ignore[union-attr]
        f"✅ Created: <b>{item.title}</b>\nUse /today or /date to view it.",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer("Item created!")


@router.callback_query(F.data == "quick:add:cancel")
async def on_quick_add_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Quick add cancelled.", reply_markup=main_menu_keyboard())  # type: ignore[union-attr]
    await callback.answer()


# ---------------------------------------------------------------------------
# /items
# ---------------------------------------------------------------------------
@router.message(Command("items"))
async def cmd_items(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        items = await svc.list_upcoming_items(user)
    if not items:
        await message.answer(
            "No upcoming items. Use /new to create one.",
            reply_markup=main_menu_keyboard(),
        )
        return
    lines = ["📋 <b>Upcoming items</b>"]
    for it in items:
        when = it.due_at or it.start_at
        lines.append(
            f"• <b>{it.title}</b> ({it.item_type.value}, {it.priority.value})"
            + (f" — {when:%d %b %H:%M}" if when else "")
        )
    await message.answer("\n".join(lines), reply_markup=main_menu_keyboard())


# ---------------------------------------------------------------------------
# /settings
# ---------------------------------------------------------------------------
@router.message(Command("settings"))
async def cmd_settings(message: Message) -> None:
    await message.answer(
        "⚙️ <b>Settings</b>\n\nChoose what to configure:",
        reply_markup=settings_keyboard(),
    )


# Register this router with the dispatcher
dp.include_router(router)

__all__ = ["router"]

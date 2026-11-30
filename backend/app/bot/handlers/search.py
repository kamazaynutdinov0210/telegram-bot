"""Global search command for Telegram."""

from __future__ import annotations

from html import escape

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.dispatcher import dp
from app.bot.service import BotService
from app.core.config import get_settings
from app.db.session import AsyncSessionLocal

router = Router()
settings = get_settings()


def search_text(result, query: str) -> str:
    """Render the shared search results for commands and hub FSM replies."""
    if not result.results:
        return f"🔍 No results for <b>{escape(query)}</b>."
    lines = [f"🔍 <b>{result.total} results</b> for {escape(query)}", ""]
    for item in result.results[:10]:
        lines.append(f"• <b>{escape(item.title)}</b> ({item.entity})")
        if item.snippet:
            lines.append(f"  {escape(item.snippet[:90])}")
    return "\n".join(lines)


@router.message(Command("search"))
async def cmd_search(message: Message) -> None:
    tg = message.from_user
    if not tg:
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("🔍 Usage: /search <text> — searches items and files.")
        return
    query = parts[1].strip()
    async with AsyncSessionLocal() as db:
        svc = BotService(db, settings)
        user = await svc.get_or_create_user(
            telegram_id=tg.id,
            username=tg.username,
            first_name=tg.first_name,
            last_name=tg.last_name,
        )
        try:
            result = await svc.search(user, query)
        except Exception:  # noqa: BLE001 - validation error
            await message.answer("❗ Search text must be at least 2 characters.")
            return

    await message.answer(search_text(result, query))


dp.include_router(router)

__all__ = ["router", "search_text"]

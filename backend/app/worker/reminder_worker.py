"""Persistent reminder worker.

Polls the database for due reminders, claims them atomically with
``SELECT ... FOR UPDATE SKIP LOCKED`` (safe for multiple worker instances),
sends the Telegram notification, and handles retries with exponential backoff.

On startup any reminders left in ``processing`` are reset to ``pending`` so a
crash mid-delivery never loses a reminder.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.bot.dispatcher import create_bot
from app.bot.keyboards import mini_app_url
from app.core.config import Settings, get_settings
from app.models.calendar_item import CalendarItem, ItemPriority, ItemType
from app.models.reminder import Reminder, ReminderStatus
from app.models.user import User

logger = logging.getLogger("chronomate.worker")

# ---------------------------------------------------------------------------
# Message formatting
# ---------------------------------------------------------------------------

_TYPE_EMOJI = {
    ItemType.EVENT: "📅",
    ItemType.ASSIGNMENT: "📚",
    ItemType.EXAM: "📝",
    ItemType.TASK: "✅",
}

_PRIORITY_EMOJI = {
    ItemPriority.LOW: "🟢",
    ItemPriority.MEDIUM: "🟡",
    ItemPriority.HIGH: "🟠",
    ItemPriority.URGENT: "🔴",
}


def reminder_message_text(
    *,
    title: str,
    item_type: ItemType,
    priority: ItemPriority,
    due_at: datetime | None,
    start_at: datetime | None,
    course_name: str | None = None,
) -> str:
    """Compact, actionable reminder message with deadline context."""
    is_deadline = due_at is not None
    when = due_at or start_at
    when_str = when.strftime("%d %b, %H:%M") if when else "soon"
    label = "Deadline" if is_deadline else "Starts"
    context = f"{_PRIORITY_EMOJI.get(priority, '🟡')} {priority.value.capitalize()}"
    if course_name:
        context += f" • {course_name}"
    return (
        f"🔔 <b>ChronoMate reminder</b>\n"
        f"{_TYPE_EMOJI.get(item_type, '📅')} <b>{title}</b>\n"
        f"⏰ {label}: {when_str}  |  {context}\n\n"
        "Use the buttons below to act on this item."
    )


def reminder_keyboard(item_id: str) -> InlineKeyboardMarkup:
    """Actionable buttons; callbacks re-check ownership before acting."""
    kb = InlineKeyboardBuilder()
    kb.button(text="📅 Open item", callback_data=f"item:view|{item_id}")
    kb.button(text="📂 View files", callback_data=f"item:files|{item_id}")
    kb.button(text="✅ Complete", callback_data=f"item:complete|{item_id}")
    kb.button(text="😴 Snooze 10m", callback_data=f"rem:snooze|{item_id}")
    url = mini_app_url()
    if url:
        kb.button(text="🚀 Open app", web_app=WebAppInfo(url=url))
    if url:
        kb.adjust(2, 2, 1)
    else:
        kb.adjust(2, 2)
    return kb.as_markup()


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------

class ReminderWorker:
    """Background loop that delivers due reminders."""

    def __init__(
        self,
        settings: Settings | None = None,
        poll_interval_seconds: float | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.poll_interval = poll_interval_seconds or float(
            self.settings.REMINDER_POLL_INTERVAL_SECONDS
        )
        # Build a settings-scoped engine + session factory so the worker is
        # independently configurable (and testable against SQLite).
        self._engine = create_async_engine(
            self.settings.DATABASE_URL,
            echo=False,
            pool_pre_ping=True,
        )
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        self._stop = asyncio.Event()
        self._bot = None

    async def _bot_instance(self):
        if self._bot is None:
            self._bot = create_bot()
        return self._bot

    async def run(self) -> None:
        logger.info("Reminder worker starting (poll interval %ss).", self.poll_interval)
        await self._recover_interrupted()
        try:
            while not self._stop.is_set():
                try:
                    await self._process_due_reminders()
                except Exception:  # noqa: BLE001 - keep loop alive
                    logger.exception("Error processing reminders")
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
                except TimeoutError:
                    pass
        finally:
            if self._bot is not None:
                await self._bot.session.close()
            await self._engine.dispose()
            logger.info("Reminder worker stopped.")

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------------------ recovery
    async def _recover_interrupted(self) -> None:
        """Reset reminders stuck in processing after a crash."""
        async with self._session_factory() as db:
            stmt = (
                update(Reminder)
                .where(Reminder.status == ReminderStatus.PROCESSING)
                .values(status=ReminderStatus.PENDING, next_retry_at=datetime.now(UTC))
                .execution_options(synchronize_session=False)
            )
            result = await db.execute(stmt)
            await db.commit()
            if result.rowcount:
                logger.info("Recovered %d interrupted reminders.", result.rowcount)

    # -------------------------------------------------------- main processing
    async def _process_due_reminders(self) -> None:
        now = datetime.now(UTC)
        async with self._session_factory() as db:
            # Claim due reminders atomically; SKIP LOCKED avoids worker clashes.
            stmt = (
                select(Reminder)
                .where(
                    Reminder.status == ReminderStatus.PENDING,
                    or_(
                        Reminder.remind_at <= now,
                        and_(
                            Reminder.next_retry_at.is_not(None),
                            Reminder.next_retry_at <= now,
                        ),
                    ),
                )
                .order_by(Reminder.remind_at.asc())
                .limit(self.settings.REMINDER_BATCH_SIZE)
                .with_for_update(skip_locked=True)
            )
            result = await db.execute(stmt)
            reminders = list(result.scalars().all())
            if not reminders:
                return

            for rem in reminders:
                await self._deliver_reminder(db, rem, now)

            await db.commit()

    # ---------------------------------------------------------------- delivery
    async def _deliver_reminder(
        self,
        db: AsyncSession,
        rem: Reminder,
        now: datetime,
    ) -> None:
        # Load item + user within the same transaction for ownership context.
        item = await db.get(CalendarItem, rem.item_id)
        user = await db.get(User, rem.user_id)
        if item is None or user is None:
            rem.status = ReminderStatus.FAILED
            rem.last_error = "Item or user not found."
            return

        # Idempotency: never deliver twice.
        if rem.status == ReminderStatus.SENT or rem.sent_at is not None:
            rem.status = ReminderStatus.SENT
            return

        rem.status = ReminderStatus.PROCESSING
        rem.retry_count += 1

        bot = await self._bot_instance()
        try:
            text = reminder_message_text(
                title=item.title,
                item_type=item.item_type,
                priority=item.priority,
                due_at=item.due_at,
                start_at=item.start_at,
                course_name=item.course_name,
            )
            await bot.send_message(
                chat_id=user.telegram_id,
                text=text,
                reply_markup=reminder_keyboard(str(rem.item_id)),
            )
            rem.status = ReminderStatus.SENT
            rem.sent_at = now
            rem.next_retry_at = None
            rem.last_error = None
            logger.info("Reminder %s delivered to user %s.", rem.id, user.telegram_id)
        except Exception as exc:  # noqa: BLE001 - retry handling
            error = str(exc)[:500]
            rem.last_error = error
            if rem.retry_count >= rem.max_retries:
                rem.status = ReminderStatus.FAILED
                rem.next_retry_at = None
                logger.warning(
                    "Reminder %s failed after %d retries: %s",
                    rem.id,
                    rem.retry_count,
                    error,
                )
            else:
                rem.status = ReminderStatus.PENDING
                # Exponential backoff: 2^retry_count * 15s, capped at 1 hour.
                backoff = min(15 * (2 ** (rem.retry_count - 1)), 3600)
                rem.next_retry_at = now + timedelta(seconds=backoff)
                logger.warning(
                    "Reminder %s attempt %d failed, retry in %ss: %s",
                    rem.id,
                    rem.retry_count,
                    backoff,
                    error,
                )

__all__ = ["ReminderWorker", "reminder_message_text", "reminder_keyboard"]

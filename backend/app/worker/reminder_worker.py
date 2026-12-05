"""Persistent reminder worker.

Polls the database for due reminders, claims them atomically with
``SELECT ... FOR UPDATE SKIP LOCKED`` (safe for multiple worker instances),
sends the Telegram notification, and handles retries with exponential backoff.

Claimed rows carry a processing lease timestamp; rows whose lease has expired are
recovered on startup. Delivery is at-least-once: retries guard against transient
Telegram failures and duplicate mitigation re-checks item lifecycle state.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from html import escape
from uuid import UUID

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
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
from app.models.calendar_item import CalendarItem, ItemPriority, ItemStatus, ItemType
from app.models.reminder import Reminder, ReminderStatus
from app.models.user import User

logger = logging.getLogger("chronomate.worker")

# Telegram Bot API hard limits.
TELEGRAM_MESSAGE_LIMIT = 4096
_TELEGRAM_RETRY_BACKOFF_CAP_SECONDS = 3600
_TELEGRAM_TEXT_LIMIT = 4096
_TELEGRAM_CAPTION_LIMIT = 1024


def _hhmm_to_minutes(value: str) -> int | None:
    """Parse an ``HH:MM`` quiet-hours boundary into minutes since midnight."""
    if not value:
        return None
    try:
        hours, minutes = (int(p) for p in value.split(":", 1))
    except (ValueError, TypeError):
        return None
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        return None
    return hours * 60 + minutes


def _within_quiet_hours(
    start_value: str, end_value: str, *, tz_name: str | None = None
) -> bool:
    """Return True when the current local time falls inside quiet hours."""
    start_minutes = _hhmm_to_minutes(start_value)
    end_minutes = _hhmm_to_minutes(end_value)
    if start_minutes is None or end_minutes is None or start_minutes == end_minutes:
        return False
    tz = None
    try:
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(tz_name) if tz_name else None
    except Exception:  # noqa: BLE001 - fall back to UTC
        tz = None
    now = datetime.now(UTC)
    now_local = now.astimezone(tz) if tz else now
    now_minutes = now_local.hour * 60 + now_local.minute
    return start_minutes <= now_minutes < end_minutes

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
        context += f" • {escape(course_name)}"
    text = (
        f"🔔 <b>ChronoMate reminder</b>\n"
        f"{_TYPE_EMOJI.get(item_type, '📅')} <b>{escape(title)}</b>\n"
        f"⏰ {label}: {when_str}  |  {context}\n\n"
        "Use the buttons below to act on this item."
    )
    if len(text) > TELEGRAM_MESSAGE_LIMIT:
        text = text[: max(0, TELEGRAM_MESSAGE_LIMIT - 3)] + "..."
    return text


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
        # Process-level heartbeat metrics (no personal data collected).
        self._metrics = {
            "delivered": 0,
            "retried": 0,
            "failed": 0,
            "suppressed": 0,
            "recovered": 0,
            "last_heartbeat": None,
        }

    def heartbeat(self) -> dict:
        """Return a snapshot of worker metrics for monitoring/health checks."""
        return dict(self._metrics)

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
                self._metrics["last_heartbeat"] = datetime.now(UTC).isoformat()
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
        """Reset reminders whose processing lease has expired (crash recovery)."""
        cutoff = (
            datetime.now(UTC)
            - timedelta(seconds=self.settings.REMINDER_PROCESSING_LEASE_SECONDS)
        )
        async with self._session_factory() as db:
            stmt = (
                update(Reminder)
                .where(
                    Reminder.status == ReminderStatus.PROCESSING,
                    or_(
                        Reminder.processing_started_at.is_(None),
                        Reminder.processing_started_at < cutoff,
                    ),
                )
                .values(
                    status=ReminderStatus.PENDING,
                    processing_started_at=None,
                    next_retry_at=datetime.now(UTC),
                )
                .execution_options(synchronize_session=False)
            )
            result = await db.execute(stmt)
            await db.commit()
            if result.rowcount:
                self._metrics["recovered"] += int(result.rowcount or 0)
                logger.info(
                    "Recovered %d interrupted reminders.", result.rowcount
                )

    # -------------------------------------------------------- main processing
    async def _claim_due_reminders(self) -> list[UUID]:
        """Atomically claim due reminders; SKIP LOCKED supports multiple workers."""
        now = datetime.now(UTC)
        async with self._session_factory() as db:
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
            reminders = list((await db.execute(stmt)).scalars().all())
            claimed: list[UUID] = []
            for rem in reminders:
                rem.status = ReminderStatus.PROCESSING
                rem.processing_started_at = now
                claimed.append(rem.id)
            await db.commit()
            return claimed

    async def _process_due_reminders(self) -> None:
        claimed_ids = await self._claim_due_reminders()
        if not claimed_ids:
            return
        for rem_id in claimed_ids:
            async with self._session_factory() as db:
                rem = await db.get(Reminder, rem_id)
                if rem is None or rem.status != ReminderStatus.PROCESSING:
                    continue
                try:
                    await self._deliver_reminder(db, rem, datetime.now(UTC))
                except Exception:  # noqa: BLE001 - keep worker alive; lease drives recovery
                    logger.exception("Error processing reminder %s", rem_id)
                await db.commit()

    # ---------------------------------------------------------------- delivery
    def _retry_or_fail(
        self,
        rem: Reminder,
        now: datetime,
        error: str,
        *,
        retry_after: int | None = None,
    ) -> None:
        rem.last_error = error[:500]
        rem.processing_started_at = None
        if rem.retry_count >= rem.max_retries:
            rem.status = ReminderStatus.FAILED
            rem.next_retry_at = None
            logger.warning(
                "Reminder %s failed after %d retries: %s",
                rem.id,
                rem.retry_count,
                rem.last_error,
            )
            return
        backoff = retry_after if retry_after else min(
            15 * (2 ** max(rem.retry_count - 1, 0)), _TELEGRAM_RETRY_BACKOFF_CAP_SECONDS
        )
        self._metrics["retried"] += 1
        rem.status = ReminderStatus.PENDING
        rem.next_retry_at = now + timedelta(seconds=backoff)
        logger.warning(
            "Reminder %s attempt %d failed, retry in %ss: %s",
            rem.id,
            rem.retry_count,
            backoff,
            rem.last_error,
        )

    def _fail(self, rem: Reminder, error: str) -> None:
        self._metrics["failed"] += 1
        rem.status = ReminderStatus.FAILED
        rem.processing_started_at = None
        rem.next_retry_at = None
        rem.last_error = error[:500]
        logger.warning("Reminder %s failed permanently: %s", rem.id, rem.last_error)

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
            self._fail(rem, "Item or user not found.")
            return

        # Idempotency: never deliver twice.
        if rem.status == ReminderStatus.SENT or rem.sent_at is not None:
            rem.status = ReminderStatus.SENT
            rem.processing_started_at = None
            return

        # Respect user notification preferences (reminders on + quiet hours).
        prefs = user.notification_prefs if isinstance(user.notification_prefs, dict) else {}
        if not bool(prefs.get("reminders_enabled", True)) or _within_quiet_hours(
            str(prefs.get("quiet_hours_start") or ""),
            str(prefs.get("quiet_hours_end") or ""),
            tz_name=user.timezone,
        ):
            rem.status = ReminderStatus.CANCELLED
            rem.processing_started_at = None
            rem.next_retry_at = None
            rem.last_error = "Suppressed by notification preferences."
            self._metrics["suppressed"] += 1
            return

        # Skip reminders whose item was deleted (via status) or completed/cancelled.
        if item.status in (ItemStatus.COMPLETED, ItemStatus.CANCELLED):
            rem.status = ReminderStatus.CANCELLED
            rem.processing_started_at = None
            rem.next_retry_at = None
            rem.last_error = "Item is no longer active."
            self._metrics["suppressed"] += 1
            return

        # Skip reminders superseded by a newer pending reminder (e.g. rescheduled).
        superseded = await db.scalar(
            select(Reminder.id).where(
                Reminder.item_id == rem.item_id,
                Reminder.id != rem.id,
                Reminder.status == ReminderStatus.PENDING,
                Reminder.remind_at > rem.remind_at,
            ).limit(1)
        )
        if superseded is not None:
            rem.status = ReminderStatus.CANCELLED
            rem.processing_started_at = None
            rem.next_retry_at = None
            rem.last_error = "Reminder superseded by a newer schedule."
            self._metrics["suppressed"] += 1
            return

        rem.retry_count += 1
        rem.processing_started_at = now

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
            rem.processing_started_at = None
            self._metrics["delivered"] += 1
            logger.info("Reminder %s delivered to user %s.", rem.id, user.telegram_id)
        except TelegramRetryAfter as exc:
            retry_after = max(int(getattr(exc, "retry_after", 0) or 0), 1)
            self._retry_or_fail(
                rem,
                now,
                f"Telegram rate limited: retry after {retry_after}s.",
                retry_after=retry_after,
            )
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            # Blocked bot or invalid chat: no point retrying later.
            self._fail(rem, str(exc))
        except TelegramAPIError as exc:
            self._retry_or_fail(rem, now, str(exc))
        except Exception as exc:  # noqa: BLE001 - retry transient failures
            self._retry_or_fail(rem, now, str(exc))

__all__ = ["ReminderWorker", "reminder_message_text", "reminder_keyboard"]

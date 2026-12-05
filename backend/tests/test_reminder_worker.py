"""Tests for the persistent reminder worker."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from aiogram.exceptions import TelegramRetryAfter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.base import Base
from app.models.calendar_item import CalendarItem, ItemPriority, ItemStatus, ItemType
from app.models.reminder import Reminder, ReminderStatus
from app.models.user import User
from app.worker.reminder_worker import ReminderWorker, reminder_message_text


class FakeBot:
    """Minimal bot double that records sent messages."""

    def __init__(self, *, fail: bool = False) -> None:
        self.sent: list[dict] = []
        self.fail = fail
        self.session = FakeSession()

    async def send_message(self, *, chat_id, text, reply_markup=None):
        if self.fail:
            raise RuntimeError("Telegram temporarily unavailable")
        self.sent.append({"chat_id": chat_id, "text": text, "reply_markup": reply_markup})


class FakeSession:
    async def close(self) -> None:
        return None


async def _seed(
    db: AsyncSession,
    *,
    remind_at: datetime,
    status: ReminderStatus,
    processing_started_at: datetime | None = None,
    item_status: ItemStatus = ItemStatus.PENDING,
    notification_prefs: dict | None = None,
):
    user = User(
        telegram_id=123456,
        username="student",
        timezone="UTC",
        notification_prefs=notification_prefs,
    )
    db.add(user)
    await db.flush()
    item = CalendarItem(
        user_id=user.id,
        title="CS301 Midterm",
        item_type=ItemType.EXAM,
        status=item_status,
        start_at=datetime.now(UTC) + timedelta(days=1),
        timezone="UTC",
    )
    db.add(item)
    await db.flush()
    rem = Reminder(
        user_id=user.id,
        item_id=item.id,
        remind_at=remind_at,
        status=status,
        idempotency_key=f"rem-{item.id}-{uuid4().hex}",
        processing_started_at=processing_started_at,
    )
    db.add(rem)
    await db.commit()
    return rem, user, item


@pytest.mark.asyncio
async def test_due_reminder_is_delivered_once(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with worker._session_factory() as db:
        rem, user, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
        )
        reminder_id = rem.id
        telegram_id = user.telegram_id

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    await worker._process_due_reminders()

    assert len(fake_bot.sent) == 1
    assert fake_bot.sent[0]["chat_id"] == telegram_id
    assert "CS301 Midterm" in fake_bot.sent[0]["text"]

    # Verify it was marked sent.
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.SENT
        assert updated.sent_at is not None
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_retry_backoff_on_failure(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
        )
        reminder_id = rem.id

    fake_bot = FakeBot(fail=True)

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    await worker._process_due_reminders()

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.PENDING
        assert updated.retry_count == 1
        assert updated.next_retry_at is not None
        assert updated.last_error is not None
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_recovery_resets_processing_reminders(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PROCESSING,
        )
        reminder_id = rem.id

    await worker._recover_interrupted()

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.PENDING
        assert updated.next_retry_at is not None
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_recovery_keeps_fresh_processing_claim(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # An expired lease is a day old; well below the default 600s lease is fresh.
    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PROCESSING,
            processing_started_at=datetime.now(UTC) - timedelta(seconds=30),
        )
        reminder_id = rem.id

    await worker._recover_interrupted()

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.PROCESSING
        assert updated.next_retry_at is None
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_recovery_resumes_expired_processing_claim(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PROCESSING,
            processing_started_at=datetime.now(UTC) - timedelta(days=1),
        )
        reminder_id = rem.id

    await worker._recover_interrupted()

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.PENDING
        assert updated.processing_started_at is None
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_delivered_reminder_skips_completed_item(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake_bot = FakeBot()
    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
            item_status=ItemStatus.COMPLETED,
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    assert fake_bot.sent == []
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.CANCELLED
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_delivered_reminder_skips_cancelled_item(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
            item_status=ItemStatus.CANCELLED,
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    assert fake_bot.sent == []
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.CANCELLED
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_delivered_reminder_skips_superseded_reminder(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, user, item = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
        )
        superseded = Reminder(
            user_id=user.id,
            item_id=item.id,
            remind_at=datetime.now(UTC) + timedelta(days=3),
            status=ReminderStatus.PENDING,
            idempotency_key=f"rem-{item.id}-{uuid4().hex}",
        )
        db.add(superseded)
        await db.commit()

        reminder_id = rem.id

    await worker._process_due_reminders()

    assert fake_bot.sent == []
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.CANCELLED
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_telegram_rate_limit_honors_retry_after(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    class RateLimitedBot:
        async def send_message(self, **kwargs):
            raise TelegramRetryAfter(
                method=None,
                message="Too Many Requests",
                retry_after=42,
            )

    async def rate_limited_bot_instance():
        return RateLimitedBot()

    worker._bot_instance = rate_limited_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.PENDING
        assert updated.retry_count == 1
        assert updated.next_retry_at is not None
        assert updated.next_retry_at > (
            datetime.now(UTC).replace(tzinfo=None) + timedelta(seconds=30)
        )
    await worker._engine.dispose()


def test_reminder_message_escapes_html_in_title() -> None:
    text = reminder_message_text(
        title="<b>evil</b> & friends",
        item_type=ItemType.ASSIGNMENT,
        priority=ItemPriority.HIGH,
        due_at=datetime.now(UTC),
        start_at=None,
        course_name="<script>CS</script>",
    )
    assert "<b>evil</b>" not in text
    assert "&lt;b&gt;evil&lt;/b&gt;" in text
    assert "<script>" not in text


def test_reminder_message_respects_telegram_length_limit() -> None:
    text = reminder_message_text(
        title="A" * 5000,
        item_type=ItemType.TASK,
        priority=ItemPriority.LOW,
        due_at=None,
        start_at=None,
    )
    assert len(text) <= 4096
    assert len(text) > 0


@pytest.mark.asyncio
async def test_worker_respects_disabled_reminders(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
            notification_prefs={"reminders_enabled": False},
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    assert fake_bot.sent == []
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.CANCELLED
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_worker_respects_quiet_hours(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    # "00:00" - "23:59" covers the whole day → suppressed.
    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
            notification_prefs={
                "reminders_enabled": True,
                "quiet_hours_start": "00:00",
                "quiet_hours_end": "23:59",
            },
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    assert fake_bot.sent == []
    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.CANCELLED
    await worker._engine.dispose()


@pytest.mark.asyncio
async def test_worker_heartbeat_metrics(test_settings: Settings) -> None:
    worker = ReminderWorker(settings=test_settings)
    async with worker._engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    hb = worker.heartbeat()
    assert hb["delivered"] == 0
    assert hb["retried"] == 0
    assert hb["failed"] == 0
    assert hb["suppressed"] == 0
    assert hb["recovered"] == 0
    assert hb["last_heartbeat"] is None

    fake_bot = FakeBot()

    async def fake_bot_instance():
        return fake_bot

    worker._bot_instance = fake_bot_instance  # type: ignore[method-assign]

    async with worker._session_factory() as db:
        rem, _, _ = await _seed(
            db,
            remind_at=datetime.now(UTC) - timedelta(minutes=5),
            status=ReminderStatus.PENDING,
        )
        reminder_id = rem.id

    await worker._process_due_reminders()

    hb = worker.heartbeat()
    assert hb["delivered"] == 1
    assert hb["suppressed"] == 0

    async with worker._session_factory() as db:
        from sqlalchemy import select

        result = await db.execute(select(Reminder).where(Reminder.id == reminder_id))
        updated = result.scalar_one()
        assert updated.status == ReminderStatus.SENT
    await worker._engine.dispose()

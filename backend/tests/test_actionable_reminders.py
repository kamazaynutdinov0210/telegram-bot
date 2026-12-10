"""Actionable reminder cards: formatting, callbacks, ownership-safe actions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import callbacks
from app.core.config import Settings
from app.models.calendar_item import ItemPriority, ItemType
from app.models.reminder import Reminder, ReminderStatus
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate
from app.services.calendar_service import CalendarService
from app.worker.reminder_worker import reminder_keyboard, reminder_message_text


def test_reminder_message_has_context() -> None:
    text = reminder_message_text(
        title="CS301 Final",
        item_type=ItemType.EXAM,
        priority=ItemPriority.URGENT,
        due_at=datetime(2026, 12, 15, 9, 0, tzinfo=UTC),
        start_at=None,
        course_name="CS301",
    )
    assert "CS301 Final" in text
    assert "Deadline" in text and "15 Dec, 09:00" in text
    assert "Urgent" in text and "CS301" in text


def test_reminder_keyboard_has_actions() -> None:
    markup = reminder_keyboard("550e8400-e29b-41d4-a716-446655440000")
    buttons = [b for row in markup.inline_keyboard for b in row]
    data = [b.callback_data for b in buttons if b.callback_data]
    assert "item:view|550e8400-e29b-41d4-a716-446655440000" in data
    assert "item:files|550e8400-e29b-41d4-a716-446655440000" in data
    assert "item:complete|550e8400-e29b-41d4-a716-446655440000" in data
    assert "rem:snooze|550e8400-e29b-41d4-a716-446655440000" in data


@pytest.mark.asyncio
async def test_snooze_and_cancel_are_owner_scoped(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    alice = User(telegram_id=1)
    bob = User(telegram_id=2)
    db_session.add_all([alice, bob])
    await db_session.flush()

    svc = CalendarService(db_session, test_settings)
    item = await svc.create_item(
        alice,
        CalendarItemCreate(
            title="Physics Lab",
            item_type=ItemType.ASSIGNMENT,
            due_at=datetime.now(UTC) + timedelta(days=1),
        ),
    )

    # Bob cannot snooze or cancel Alice's reminder.
    with pytest.raises(HTTPException) as snooze_err:
        await svc.snooze_reminder(bob, item.id)
    assert snooze_err.value.status_code == 404

    with pytest.raises(HTTPException) as cancel_err:
        await svc.cancel_reminders(bob, item.id)
    assert cancel_err.value.status_code == 404

    # Alice can snooze (new pending reminder created) and then cancel it.
    await svc.snooze_reminder(alice, item.id, minutes=10)
    pending = (
        await db_session.execute(
            select(Reminder).where(
                Reminder.item_id == item.id,
                Reminder.status == ReminderStatus.PENDING,
            )
        )
    ).scalars().all()
    assert len(pending) == 1

    await svc.cancel_reminders(alice, item.id)
    after = (
        await db_session.execute(
            select(Reminder).where(
                Reminder.item_id == item.id,
                Reminder.status == ReminderStatus.PENDING,
            )
        )
    ).scalars().all()
    assert after == []


@pytest.mark.asyncio
async def test_set_reminder_is_owner_scoped_and_replaces_pending(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    alice = User(telegram_id=1)
    bob = User(telegram_id=2)
    db_session.add_all([alice, bob])
    await db_session.flush()

    svc = CalendarService(db_session, test_settings)
    item = await svc.create_item(
        alice,
        CalendarItemCreate(
            title="Physics Lab",
            item_type=ItemType.ASSIGNMENT,
            due_at=datetime.now(UTC) + timedelta(days=2),
        ),
    )

    remind_at = datetime.now(UTC) + timedelta(hours=5)
    with pytest.raises(HTTPException) as err:
        await svc.set_reminder(bob, item.id, remind_at)
    assert err.value.status_code == 404

    await svc.set_reminder(alice, item.id, remind_at)
    pending = (
        await db_session.execute(
            select(Reminder).where(
                Reminder.item_id == item.id,
                Reminder.status == ReminderStatus.PENDING,
            )
        )
    ).scalars().all()
    assert len(pending) == 1
    # SQLite drops tzinfo on round-trip; compare wall-clock values.
    assert pending[0].remind_at.replace(tzinfo=UTC) == remind_at

    # Setting again replaces (cancels) the previous pending reminder.
    later = remind_at + timedelta(hours=1)
    await svc.set_reminder(alice, item.id, later)
    pending = (
        await db_session.execute(
            select(Reminder).where(
                Reminder.item_id == item.id,
                Reminder.status == ReminderStatus.PENDING,
            )
        )
    ).scalars().all()
    assert len(pending) == 1
    assert pending[0].remind_at.replace(tzinfo=UTC) == later


class _FakeSessionCM:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *exc):
        return False


@pytest.mark.asyncio
async def test_reminder_view_button_enters_set_reminder_fsm(monkeypatch) -> None:
    item_id = uuid4()
    item = SimpleNamespace(title="Physics Lab")

    class FakeService:
        def __init__(self, db, settings) -> None:
            self.db = db
            self.settings = settings

        async def get_or_create_user(self, **kwargs):
            return SimpleNamespace(timezone="UTC")

        async def get_owned_item_or_none(self, user, owned_id):
            assert owned_id == item_id
            return item

    monkeypatch.setattr(callbacks, "AsyncSessionLocal", lambda: _FakeSessionCM())
    monkeypatch.setattr(callbacks, "BotService", FakeService)

    state = SimpleNamespace(set_state=AsyncMock(), update_data=AsyncMock())
    callback = SimpleNamespace(
        data=f"rem:view|{item_id}",
        from_user=SimpleNamespace(id=123, username="u", first_name="A", last_name="B"),
        message=SimpleNamespace(edit_text=AsyncMock()),
        answer=AsyncMock(),
    )
    await callbacks.on_reminder_view(callback, state)

    state.set_state.assert_awaited_once_with(callbacks.STATE_SET_REMINDER)
    state.update_data.assert_awaited_once_with(item_id=str(item_id))
    edited = callback.message.edit_text.await_args.args[0]
    assert "Set reminder" in edited
    assert "Physics Lab" in edited


@pytest.mark.asyncio
async def test_set_reminder_text_parses_and_creates_reminder(monkeypatch) -> None:
    item_id = uuid4()
    item = SimpleNamespace(title="Physics Lab")
    created: dict = {}

    class FakeService:
        def __init__(self, db, settings) -> None:
            self.db = db
            self.settings = settings

        async def get_or_create_user(self, **kwargs):
            return SimpleNamespace(timezone="UTC")

        async def get_owned_item_or_none(self, user, owned_id):
            assert owned_id == item_id
            return item

        async def set_reminder(self, user, owned_id, remind_at) -> None:
            created["item_id"] = owned_id
            created["remind_at"] = remind_at

    monkeypatch.setattr(callbacks, "AsyncSessionLocal", lambda: _FakeSessionCM())
    monkeypatch.setattr(callbacks, "BotService", FakeService)

    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"item_id": str(item_id)}),
        clear=AsyncMock(),
    )
    message = SimpleNamespace(
        text="tomorrow 9am",
        from_user=SimpleNamespace(id=123, username="u", first_name="A", last_name="B"),
        answer=AsyncMock(),
    )
    await callbacks.on_set_reminder_text(message, state)

    assert created["item_id"] == item_id
    assert created["remind_at"] > datetime.now(UTC)
    state.clear.assert_awaited_once()
    answered = message.answer.await_args.args[0]
    assert "Reminder set" in answered
    assert "Physics Lab" in answered

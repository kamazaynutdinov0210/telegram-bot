"""Actionable reminder cards: formatting, callbacks, ownership-safe actions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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

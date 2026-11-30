from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Attachment,
    CalendarItem,
    ItemPriority,
    ItemStatus,
    ItemType,
    Reminder,
    ReminderStatus,
    User,
)


@pytest.mark.asyncio
async def test_models_persist_relationships(db_session: AsyncSession) -> None:
    user = User(telegram_id=10001, username="student1", timezone="Asia/Singapore")
    db_session.add(user)
    await db_session.flush()

    now = datetime.now(UTC)
    item = CalendarItem(
        user_id=user.id,
        title="CS301 Midterm Exam",
        item_type=ItemType.EXAM,
        priority=ItemPriority.HIGH,
        status=ItemStatus.PENDING,
        start_at=now + timedelta(days=3),
        end_at=now + timedelta(days=3, hours=2),
        timezone="Asia/Singapore",
        course_name="CS301",
    )
    db_session.add(item)
    await db_session.flush()

    attachment = Attachment(
        user_id=user.id,
        item_id=item.id,
        display_name="Midterm_Syllabus.pdf",
        original_filename="syllabus.pdf",
        mime_type="application/pdf",
        file_extension="pdf",
        size_bytes=2048,
        sha256_checksum="a" * 64,
        storage_key=f"{user.id}/test-file.bin",
    )
    reminder = Reminder(
        user_id=user.id,
        item_id=item.id,
        remind_at=now + timedelta(days=2),
        status=ReminderStatus.PENDING,
        idempotency_key=f"rem-{item.id}-1",
    )
    db_session.add_all([attachment, reminder])
    await db_session.commit()

    # Verify rescheduling preserves attachment
    item.start_at = now + timedelta(days=5)
    await db_session.commit()

    fetched_att = (
        await db_session.execute(select(Attachment).where(Attachment.item_id == item.id))
    ).scalar_one()
    assert fetched_att.display_name == "Midterm_Syllabus.pdf"
    assert fetched_att.is_deleted is False

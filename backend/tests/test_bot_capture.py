"""Integration tests: confirmed capture creates a real item with its file."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.service import BotService
from app.core.config import Settings
from app.services.capture_service import CaptureService

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


@pytest.mark.asyncio
async def test_confirmed_capture_creates_item_and_keeps_file(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    svc = BotService(db=db_session, settings=test_settings)
    user = await svc.get_or_create_user(telegram_id=77001, username="capturer")

    draft = CaptureService.extract(
        "CS301 Assignment 2 due Friday 5pm high priority https://example.com/hw2",
        tz_name="UTC",
        source_reference="Forwarded from @course_channel",
    )

    # The draft alone must not create anything.
    assert await svc.calendar.repo.list_items(user.id) == []

    item, attach_error = await svc.create_from_capture(
        user,
        draft,
        file_bytes=PDF,
        filename="lab2.pdf",
        telegram_file_id="telegram-file-id",
    )
    assert attach_error is None
    assert item.title == draft.title

    stored = await svc.calendar.repo.get_owned(user.id, item.id)
    assert stored is not None
    assert stored.item_type.value == "assignment"
    assert "Link: https://example.com/hw2" in (stored.description or "")
    assert len(stored.attachments) == 1
    assert stored.attachments[0].display_name == "lab2.pdf"
    assert stored.attachments[0].telegram_file_id == "telegram-file-id"

    disk_file = Path(test_settings.FILE_STORAGE_ROOT) / stored.attachments[0].storage_key
    assert disk_file.read_bytes() == PDF


@pytest.mark.asyncio
async def test_capture_without_file_still_creates_item(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    svc = BotService(db=db_session, settings=test_settings)
    user = await svc.get_or_create_user(telegram_id=77002)
    draft = CaptureService.extract("Read chapter 4 tomorrow urgent", tz_name="UTC")

    item, attach_error = await svc.create_from_capture(user, draft)
    assert attach_error is None
    assert item.priority.value == "urgent"
    assert item.attachments == []

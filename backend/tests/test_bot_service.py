"""Tests for the Telegram BotService business logic."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.service import BotService
from app.core.config import Settings
from app.models.calendar_item import ItemPriority, ItemType


@pytest.mark.asyncio
async def test_create_user_and_quick_add_item(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    svc = BotService(db=db_session, settings=test_settings)
    user = await svc.get_or_create_user(
        telegram_id=9001,
        username="student",
        first_name="Ada",
    )
    assert user.telegram_id == 9001

    item, confidence = await svc.create_item_from_nlp(
        user,
        "CS301 Assignment 2 due tomorrow 11:59pm high priority",
    )
    assert item.item_type == ItemType.ASSIGNMENT
    assert item.priority == ItemPriority.HIGH
    assert item.title == "CS301 Assignment 2"
    assert item.due_at is not None
    assert 0.0 < confidence <= 1.0


@pytest.mark.asyncio
async def test_date_detail_text(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    svc = BotService(db=db_session, settings=test_settings)
    user = await svc.get_or_create_user(telegram_id=9002)
    text, keyboard = await svc.get_date_detail_text(user, date(2026, 12, 1))
    assert "2026-12-01" in text
    assert user.timezone in text or "UTC" in text
    assert "No events or assignments" in text
    assert keyboard is not None

    # Re-registration is idempotent
    user2 = await svc.get_or_create_user(telegram_id=9002)
    assert user2.id == user.id


@pytest.mark.asyncio
async def test_user_timezone_default_utc(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    svc = BotService(db=db_session, settings=test_settings)
    user = await svc.get_or_create_user(telegram_id=9003)
    assert user.timezone == "UTC"

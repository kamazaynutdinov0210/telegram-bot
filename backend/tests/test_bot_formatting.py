"""Tests for the compact day agenda sent by the Telegram bot (design direction A)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace

from app.bot.formatting import date_agenda_text
from app.models.calendar_item import ItemStatus, ItemType


def _item(**kw) -> SimpleNamespace:
    base = dict(
        title="Item",
        item_type=ItemType.EVENT,
        status=ItemStatus.PENDING,
        start_at=None,
        end_at=None,
        due_at=None,
        all_day=False,
        location=None,
        course_name=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_agenda_lists_items_with_local_times_and_summary() -> None:
    items = [
        _item(
            title="Calculus II — Lecture",
            start_at=datetime(2026, 12, 21, 5, 30, tzinfo=UTC),
            location="Room 204",
            course_name="MATH201",
        ),
        _item(
            title="Lab report",
            item_type=ItemType.ASSIGNMENT,
            due_at=datetime(2026, 12, 21, 9, 0, tzinfo=UTC),
        ),
    ]
    text = date_agenda_text(date(2026, 12, 21), "Asia/Tashkent", items)

    lines = text.splitlines()
    assert lines[0] == "📅 <b>Monday, 21 December</b>"
    # 05:30 UTC is 10:30 in Tashkent (UTC+5).
    assert "📅 <code>10:30</code>  <b>Calculus II — Lecture</b>" in text
    assert "<i>Room 204 · MATH201</i>" in text
    assert "📚 <code>14:00</code>  <b>Lab report</b> — due" in text
    assert "2 items · 1 due today" in text
    assert "🌐 <code>Asia/Tashkent</code>" in text


def test_agenda_strikes_completed_and_handles_all_day() -> None:
    items = [
        _item(title="Done task", item_type=ItemType.TASK, status=ItemStatus.COMPLETED,
              due_at=datetime(2026, 12, 1, 8, 0, tzinfo=UTC)),
        _item(title="Holiday", all_day=True, start_at=datetime(2026, 12, 1, tzinfo=UTC)),
    ]
    text = date_agenda_text(date(2026, 12, 1), "UTC", items)

    assert "✅ <code>08:00</code>  <s><b>Done task</b></s>" in text
    assert "— due" not in text  # completed deadlines are not counted as due
    assert "<code>all day</code>  <b>Holiday</b>" in text
    assert "2 items · 1 done" in text
    assert text.splitlines()[0] == "📅 <b>Tuesday, 1 December</b>"


def test_agenda_escapes_html_in_user_text() -> None:
    text = date_agenda_text(
        date(2026, 12, 1), "UTC",
        [_item(title="<script>", location="A&B", start_at=datetime(2026, 12, 1, 9, tzinfo=UTC))],
    )
    assert "<b>&lt;script&gt;</b>" in text
    assert "A&amp;B" in text
    assert "<script>" not in text


def test_agenda_treats_naive_datetimes_as_utc() -> None:
    # SQLite returns stored UTC times without tzinfo; they must not be read as host-local.
    text = date_agenda_text(
        date(2026, 12, 21), "Asia/Tashkent",
        [_item(title="X", start_at=datetime(2026, 12, 21, 5, 30))],
    )
    assert "<code>10:30</code>" in text


def test_agenda_falls_back_for_unknown_timezone() -> None:
    text = date_agenda_text(
        date(2026, 12, 1), "Not/AZone",
        [_item(title="X", start_at=datetime(2026, 12, 1, 9, 15, tzinfo=UTC))],
    )
    assert "<code>09:15</code>" in text
    assert "1 item" in text and "1 items" not in text

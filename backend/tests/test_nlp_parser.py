from datetime import datetime
from zoneinfo import ZoneInfo

from app.models.calendar_item import ItemPriority, ItemType
from app.services.nlp_parser import parse_natural_language


def test_parse_assignment_tomorrow_with_course_and_priority() -> None:
    tz = ZoneInfo("Asia/Singapore")
    ref = datetime(2026, 11, 28, 10, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "CS301 Assignment 2 due tomorrow 11:59pm high priority",
        tz_name="Asia/Singapore",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.ASSIGNMENT
    assert item.priority == ItemPriority.HIGH
    assert item.course_name == "CS301"
    assert item.due_at == datetime(2026, 11, 29, 23, 59, tzinfo=tz)
    assert item.remind_at is not None
    assert parsed.confidence >= 0.9


def test_parse_exam_with_location_and_month_day() -> None:
    tz = ZoneInfo("America/New_York")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "MATH204 Midterm Exam on Dec 5 at 2:30pm in Hall B",
        tz_name="America/New_York",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.EXAM
    assert item.course_name == "MATH204"
    assert item.location == "Hall B"
    assert item.start_at == datetime(2026, 12, 5, 14, 30, tzinfo=tz)
    assert item.end_at == datetime(2026, 12, 5, 15, 30, tzinfo=tz)


def test_parse_event_with_iso_date_range_and_hashtag_course() -> None:
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 8, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Study group 2026-12-10 10am - 12pm #CS101",
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.EVENT
    assert item.course_name == "CS101"
    assert item.start_at == datetime(2026, 12, 10, 10, 0, tzinfo=tz)
    assert item.end_at == datetime(2026, 12, 10, 12, 0, tzinfo=tz)


def test_parse_urgent_task() -> None:
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 8, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Read chapter 4 today urgent",
        tz_name="UTC",
        reference_now=ref,
    )
    assert parsed.item.item_type == ItemType.TASK
    assert parsed.item.priority == ItemPriority.URGENT
    assert parsed.item.due_at is not None
    assert parsed.item.due_at.date() == ref.date()


def test_assignment_next_friday_time() -> None:
    # "Submit my database assignment next Friday at 5 PM"
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)  # Saturday
    parsed = parse_natural_language(
        "Submit my database assignment next Friday at 5 PM",
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.ASSIGNMENT
    # Friday after Sat Nov 28 2026 is Fri Dec 4 2026.
    assert item.due_at == datetime(2026, 12, 4, 17, 0, tzinfo=tz)
    assert item.all_day is False
    assert parsed.confidence >= 0.9


def test_exam_on_month_day_rolls_past_year_to_next() -> None:
    # "Computer science exam on January 15" with today Nov 28 -> next year.
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Computer science exam on January 15",
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.EXAM
    assert item.start_at == datetime(2027, 1, 15, 0, 0, tzinfo=tz)
    assert item.all_day is True
    assert parsed.confidence >= 0.8


def test_event_tomorrow_24h_time() -> None:
    # "Meeting tomorrow at 14:00"
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Meeting tomorrow at 14:00",
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.EVENT
    assert item.start_at == datetime(2026, 11, 29, 14, 0, tzinfo=tz)
    assert item.end_at == datetime(2026, 11, 29, 15, 0, tzinfo=tz)


def test_task_without_time_is_all_day_implicit_today() -> None:
    # Missing time -> all-day, anchored to today (implicit, not user-approved).
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Read chapter 4",
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.TASK
    assert item.all_day is True
    assert item.due_at == datetime(2026, 11, 28, 23, 59, tzinfo=tz)
    assert item.remind_at == datetime(2026, 11, 28, 21, 59, tzinfo=tz)


def test_non_english_month_not_supported() -> None:
    # Only English month names are parsed; German "Januar" falls back to today.
    tz = ZoneInfo("UTC")
    ref = datetime(2026, 11, 28, 9, 0, tzinfo=tz)
    parsed = parse_natural_language(
        "Exam on Januar 15",  # not an English month name
        tz_name="UTC",
        reference_now=ref,
    )
    item = parsed.item
    assert item.item_type == ItemType.EXAM
    # Unknown month -> implicit today, all-day event (start/end set, not due_at).
    assert item.start_at == datetime(2026, 11, 28, 0, 0, tzinfo=tz)
    assert item.end_at == datetime(2026, 11, 29, 0, 0, tzinfo=tz)
    assert item.all_day is True
    assert parsed.confidence < 0.8  # implicit date, no time

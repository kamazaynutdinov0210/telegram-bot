"""Tests for the Smart Capture Inbox extraction logic."""

from __future__ import annotations

from datetime import UTC, datetime

from app.models.calendar_item import ItemPriority, ItemType
from app.services.capture_service import CapturedDraft, CaptureService

REF = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)


def test_extract_assignment_with_link_and_source() -> None:
    draft = CaptureService.extract(
        "CS301 Lab Report 2 due Friday 5pm high priority https://example.com/hw2",
        tz_name="UTC",
        source_reference="Forwarded from @course_channel",
        reference_now=REF,
    )
    assert draft.item_type == ItemType.ASSIGNMENT
    assert draft.priority == ItemPriority.HIGH
    assert draft.course_name == "CS301"
    assert draft.due_at is not None and draft.due_at.hour == 17
    assert draft.source_link == "https://example.com/hw2"
    assert draft.source_reference == "Forwarded from @course_channel"
    assert "CS301" in (draft.source_excerpt or "")

    payload = draft.to_item_create()
    assert payload.title == draft.title
    assert payload.due_at == draft.due_at
    assert "Link: https://example.com/hw2" in (payload.description or "")
    assert "Source: Forwarded from @course_channel" in (payload.description or "")


def test_extract_missing_date_asks_clarification() -> None:
    draft = CaptureService.extract(
        "Finish the physics homework #PHYS101",
        tz_name="UTC",
        reference_now=REF,
    )
    assert draft.clarification is not None
    # NLP fills in an implicit "today" deadline, but it is not user-approved.
    assert draft.due_at is not None

    updated = CaptureService.apply_clarification(draft, "tomorrow 6pm", reference_now=REF)
    assert updated.due_at is not None
    assert updated.clarification is None
    assert updated.confidence >= draft.confidence


def test_cycles_are_bounded_and_dict_roundtrip() -> None:
    draft = CaptureService.extract(
        "Study group tomorrow 10am #CS101",
        tz_name="UTC",
        reference_now=REF,
    )
    original_type, original_priority = draft.item_type, draft.priority
    for _ in range(len(ItemType)):
        draft = CaptureService.cycle_type(draft)
    assert draft.item_type == original_type

    for _ in range(len(ItemPriority)):
        draft = CaptureService.cycle_priority(draft)
    assert draft.priority == original_priority

    restored = CapturedDraft.from_dict(draft.to_dict())
    assert restored.title == draft.title
    assert restored.item_type == draft.item_type
    assert restored.due_at == draft.due_at
    assert restored.source_link == draft.source_link


def test_event_capture_uses_start_not_due() -> None:
    draft = CaptureService.extract(
        "Team meeting tomorrow 9am in Hall B",
        tz_name="UTC",
        reference_now=REF,
    )
    assert draft.item_type == ItemType.EVENT
    assert draft.start_at is not None
    assert draft.location == "Hall B"

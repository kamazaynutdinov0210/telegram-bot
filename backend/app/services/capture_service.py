"""Smart Capture Inbox extraction logic.

Turns raw Telegram text, announcements, and forwarded messages into an
*editable, unconfirmed* draft. Nothing is persisted here; creation only happens
after the user explicitly confirms in the bot.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from app.models.calendar_item import ItemPriority, ItemType
from app.schemas.calendar import CalendarItemCreate
from app.services.nlp_parser import parse_natural_language

_URL_RE = re.compile(r"(https?://[^\s<>]+)", re.IGNORECASE)
_SOURCE_HINT_RE = re.compile(
    r"\b(forwarded from|via|source|posted by|announcement)\b",
    re.IGNORECASE,
)
# The NLP parser fills in "today" when no date is mentioned, so we detect an
# explicit date/time hint separately for the clarification step.
_EXPLICIT_WHEN_RE = re.compile(
    r"\b(today|tomorrow|day after tomorrow)\b"
    r"|\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)\b"
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b"
    r"|\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}:\d{2}\s*(am|pm)?\b"
    r"|\b\d{1,2}\s*(am|pm)\b",
    re.IGNORECASE,
)


@dataclass
class CapturedDraft:
    """An extracted candidate item that has NOT been created yet."""

    title: str
    description: str | None
    item_type: ItemType
    priority: ItemPriority
    course_name: str | None
    start_at: datetime | None
    end_at: datetime | None
    due_at: datetime | None
    all_day: bool
    timezone: str
    location: str | None
    source_link: str | None
    source_reference: str | None
    source_excerpt: str | None
    confidence: float
    clarification: str | None

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        for key in ("start_at", "end_at", "due_at"):
            value = data[key]
            data[key] = value.isoformat() if isinstance(value, datetime) else None
        data["item_type"] = self.item_type.value
        data["priority"] = self.priority.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CapturedDraft:
        def parse_dt(key: str) -> datetime | None:
            value = data.get(key)
            if not value:
                return None
            return datetime.fromisoformat(value)

        return cls(
            title=str(data.get("title") or "Captured item"),
            description=data.get("description"),
            item_type=ItemType(data.get("item_type", ItemType.EVENT.value)),
            priority=ItemPriority(data.get("priority", ItemPriority.MEDIUM.value)),
            course_name=data.get("course_name"),
            start_at=parse_dt("start_at"),
            end_at=parse_dt("end_at"),
            due_at=parse_dt("due_at"),
            all_day=bool(data.get("all_day", False)),
            timezone=str(data.get("timezone") or "UTC"),
            location=data.get("location"),
            source_link=data.get("source_link"),
            source_reference=data.get("source_reference"),
            source_excerpt=data.get("source_excerpt"),
            confidence=float(data.get("confidence", 0.5)),
            clarification=data.get("clarification"),
        )

    # ----------------------------------------------------------- conversion
    def to_item_create(self) -> CalendarItemCreate:
        """Build the payload for the existing CalendarService.create_item()."""
        notes = [self.description] if self.description else []
        if self.source_reference:
            notes.append(f"Source: {self.source_reference}")
        if self.source_link:
            notes.append(f"Link: {self.source_link}")
        description = "\n".join(n for n in notes if n).strip() or None
        return CalendarItemCreate(
            title=self.title,
            description=description,
            item_type=self.item_type,
            priority=self.priority,
            start_at=self.start_at,
            end_at=self.end_at,
            due_at=self.due_at,
            all_day=self.all_day,
            timezone=self.timezone,
            course_name=self.course_name,
            location=self.location,
        )


class CaptureService:
    """Extract candidate fields from raw captured text."""

    @staticmethod
    def extract(
        text: str,
        *,
        tz_name: str = "UTC",
        source_reference: str | None = None,
        reference_now: datetime | None = None,
    ) -> CapturedDraft:
        parsed = parse_natural_language(text, tz_name=tz_name, reference_now=reference_now)
        item = parsed.item

        urls = [match.group(0).rstrip(".,;:)") for match in _URL_RE.finditer(text)]
        source_link = urls[0] if urls else None
        excerpt = text.strip()[:300] or None

        description = text.strip()[:1000] or None
        # Avoid duplicating the title when it is the whole message.
        if description and description.lower() == (item.title or "").lower():
            description = None

        ambiguous = not _EXPLICIT_WHEN_RE.search(text)
        clarification: str | None = None
        if ambiguous and item.item_type in (ItemType.ASSIGNMENT, ItemType.EXAM, ItemType.TASK):
            clarification = "When is it due? e.g. 'Friday 5pm'"
        elif ambiguous:
            clarification = "When does it happen? e.g. 'tomorrow 10am'"

        confidence = parsed.confidence
        if source_link:
            confidence = min(1.0, confidence + 0.05)
        if _SOURCE_HINT_RE.search(text):
            confidence = min(1.0, confidence + 0.02)

        return CapturedDraft(
            title=item.title,
            description=description,
            item_type=item.item_type,
            priority=item.priority,
            course_name=item.course_name,
            start_at=item.start_at,
            end_at=item.end_at,
            due_at=item.due_at,
            all_day=bool(item.all_day),
            timezone=tz_name,
            location=item.location,
            source_link=source_link,
            source_reference=source_reference,
            source_excerpt=excerpt,
            confidence=round(confidence, 2),
            clarification=clarification,
        )

    @staticmethod
    def apply_clarification(
        draft: CapturedDraft,
        text: str,
        *,
        tz_name: str | None = None,
        reference_now: datetime | None = None,
    ) -> CapturedDraft:
        """Fill missing date/time fields from a clarification reply."""
        parsed = parse_natural_language(
            text,
            tz_name=tz_name or draft.timezone,
            reference_now=reference_now,
        )
        item = parsed.item
        if item.due_at is not None:
            draft.due_at = item.due_at
            draft.all_day = bool(item.all_day)
            draft.clarification = None
        elif item.start_at is not None:
            draft.start_at = item.start_at
            draft.end_at = item.end_at
            draft.all_day = bool(item.all_day)
            draft.clarification = None
        else:
            draft.clarification = "I couldn't find a date. Try 'Friday 5pm' or '2026-12-10 10am'."
        draft.confidence = min(1.0, round(draft.confidence + 0.1, 2))
        return draft

    @staticmethod
    def cycle_type(draft: CapturedDraft) -> CapturedDraft:
        order = list(ItemType)
        draft.item_type = order[(order.index(draft.item_type) + 1) % len(order)]
        return draft

    @staticmethod
    def cycle_priority(draft: CapturedDraft) -> CapturedDraft:
        order = list(ItemPriority)
        draft.priority = order[(order.index(draft.priority) + 1) % len(order)]
        return draft


__all__ = ["CapturedDraft", "CaptureService"]

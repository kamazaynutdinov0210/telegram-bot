from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.models.calendar_item import ItemPriority, ItemType
from app.schemas.calendar import CalendarItemCreate

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

_EXAM_KEYWORDS = re.compile(r"\b(exam|midterm|final|quiz|test)\b", re.IGNORECASE)
_ASSIGNMENT_KEYWORDS = re.compile(
    r"\b(assignment|homework|hw|lab|project|essay|paper|report|submit|submission|due)\b",
    re.IGNORECASE,
)
_EVENT_KEYWORDS = re.compile(
    r"\b(meeting|session|group|seminar|lecture|workshop|class|tutorial|call)\b",
    re.IGNORECASE,
)
_TASK_KEYWORDS = re.compile(r"\b(task|todo|to-do|read|review|prepare)\b", re.IGNORECASE)

_PRIORITY_PATTERNS: list[tuple[re.Pattern[str], ItemPriority]] = [
    (re.compile(r"\b(urgent|asap|critical)\b|!urgent\b", re.IGNORECASE), ItemPriority.URGENT),
    (
        re.compile(r"\bhigh\s+priority\b|\bimportant\b|!high\b", re.IGNORECASE),
        ItemPriority.HIGH,
    ),
    (re.compile(r"\blow\s+priority\b|!low\b", re.IGNORECASE), ItemPriority.LOW),
]

_COURSE_HASH_RE = re.compile(r"#([A-Za-z]{2,6}[- ]?\d{2,4}[A-Za-z]?)\b")
_COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,5}[- ]?\d{3}[A-Za-z]?)\b")
_LOCATION_RE = re.compile(
    r"\b(?:in|at|@)\s+((?:Room|Hall|Lab|Building|Bldg|Auditorium|Library)\s+[A-Za-z0-9-]+|"
    r"(?:Hall|Room)\s+[A-Za-z0-9-]+)",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_DAY_RE = re.compile(
    r"\b(?:on\s+)?(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
_DAY_MONTH_RE = re.compile(
    r"\b(?:on\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"(?:,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
_REL_WEEKDAY_RE = re.compile(
    r"\b(next|this)?\s*(monday|mon|tuesday|tue|tues|wednesday|wed|thursday|thu|thur|thurs|"
    r"friday|fri|saturday|sat|sunday|sun)\b",
    re.IGNORECASE,
)
_TIME_RANGE_RE = re.compile(
    r"\b(?:from\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:-|to|–)\s*"
    r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b",
    re.IGNORECASE,
)
_SINGLE_TIME_RE = re.compile(
    r"\b(?:at|by|due)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b|"
    r"\b(?:at|by|due)\s*(\d{1,2}):(\d{2})\b|"
    r"\b(\d{2}):(\d{2})\b",
    re.IGNORECASE,
)


@dataclass
class ParsedNaturalLanguage:
    item: CalendarItemCreate
    confidence: float


def _to_24h(hour: int, minute: int, meridiem: str | None) -> time:
    if meridiem:
        mer = meridiem.lower()
        if mer == "pm" and hour < 12:
            hour += 12
        elif mer == "am" and hour == 12:
            hour = 0
    hour = max(0, min(23, hour))
    minute = max(0, min(59, minute))
    return time(hour=hour, minute=minute)


def _infer_type(text: str) -> ItemType:
    if _EXAM_KEYWORDS.search(text):
        return ItemType.EXAM
    if _ASSIGNMENT_KEYWORDS.search(text):
        return ItemType.ASSIGNMENT
    if _EVENT_KEYWORDS.search(text):
        return ItemType.EVENT
    if _TASK_KEYWORDS.search(text):
        return ItemType.TASK
    return ItemType.EVENT


def _infer_priority(text: str) -> tuple[ItemPriority, str]:
    cleaned = text
    for pattern, prio in _PRIORITY_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(" ", cleaned)
            return prio, cleaned
    return ItemPriority.MEDIUM, cleaned


def _extract_date(text: str, today_local: date) -> tuple[date | None, str, bool]:
    """Return (parsed_date, remaining_text, explicit_date_found)."""
    m = _ISO_DATE_RE.search(text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return date(y, mo, d), text[: m.start()] + " " + text[m.end() :], True

    m = _MONTH_DAY_RE.search(text)
    if m:
        month = _MONTHS[m.group(1).lower()]
        day = int(m.group(2))
        year = int(m.group(3)) if m.group(3) else today_local.year
        candidate = date(year, month, day)
        if not m.group(3) and candidate < today_local:
            candidate = date(year + 1, month, day)
        return candidate, text[: m.start()] + " " + text[m.end() :], True

    m = _DAY_MONTH_RE.search(text)
    if m:
        day = int(m.group(1))
        month = _MONTHS[m.group(2).lower()]
        year = int(m.group(3)) if m.group(3) else today_local.year
        candidate = date(year, month, day)
        if not m.group(3) and candidate < today_local:
            candidate = date(year + 1, month, day)
        return candidate, text[: m.start()] + " " + text[m.end() :], True

    if re.search(r"\bday after tomorrow\b", text, re.IGNORECASE):
        cleaned = re.sub(r"\bday after tomorrow\b", " ", text, flags=re.IGNORECASE)
        return today_local + timedelta(days=2), cleaned, True

    if re.search(r"\btomorrow\b", text, re.IGNORECASE):
        cleaned = re.sub(r"\btomorrow\b", " ", text, flags=re.IGNORECASE)
        return today_local + timedelta(days=1), cleaned, True

    if re.search(r"\btoday\b", text, re.IGNORECASE):
        cleaned = re.sub(r"\btoday\b", " ", text, flags=re.IGNORECASE)
        return today_local, cleaned, True

    m = _REL_WEEKDAY_RE.search(text)
    if m:
        modifier = (m.group(1) or "").lower()
        target_wd = _WEEKDAYS[m.group(2).lower()]
        delta = (target_wd - today_local.weekday()) % 7
        if delta == 0 or modifier == "next":
            delta = delta if delta > 0 and modifier != "next" else (delta or 7)
            if modifier == "next" and delta <= 7 and (target_wd - today_local.weekday()) > 0:
                delta += 7
        return (
            today_local + timedelta(days=delta),
            text[: m.start()] + " " + text[m.end() :],
            True,
        )

    return None, text, False


def _extract_times(text: str) -> tuple[time | None, time | None, str]:
    m = _TIME_RANGE_RE.search(text)
    if m:
        h1, m1, mer1 = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        h2, m2, mer2 = int(m.group(4)), int(m.group(5) or 0), m.group(6)
        t1 = _to_24h(h1, m1, mer1 or mer2)
        t2 = _to_24h(h2, m2, mer2)
        return t1, t2, text[: m.start()] + " " + text[m.end() :]

    m = _SINGLE_TIME_RE.search(text)
    if m:
        if m.group(1):
            t1 = _to_24h(int(m.group(1)), int(m.group(2) or 0), m.group(3))
        elif m.group(4):
            t1 = _to_24h(int(m.group(4)), int(m.group(5)), None)
        else:
            t1 = _to_24h(int(m.group(6)), int(m.group(7)), None)
        return t1, None, text[: m.start()] + " " + text[m.end() :]

    return None, None, text


def parse_natural_language(
    text: str,
    tz_name: str = "UTC",
    reference_now: datetime | None = None,
) -> ParsedNaturalLanguage:
    """Parse natural-language event/assignment text into structured CalendarItemCreate."""
    tz = ZoneInfo(tz_name)
    now_local = (reference_now or datetime.now(tz)).astimezone(tz)
    today_local = now_local.date()

    item_type = _infer_type(text)
    priority, working = _infer_priority(text)

    # Extract course code (keep course code in title unless it was a #hashtag)
    course_name: str | None = None
    hash_match = _COURSE_HASH_RE.search(working)
    if hash_match:
        course_name = hash_match.group(1).upper().replace(" ", "")
        working = working[: hash_match.start()] + " " + working[hash_match.end() :]
    else:
        code_match = _COURSE_CODE_RE.search(working)
        if code_match:
            course_name = code_match.group(1).upper().replace(" ", "")

    # Extract location
    location: str | None = None
    loc_match = _LOCATION_RE.search(working)
    if loc_match:
        location = loc_match.group(1).strip()
        working = working[: loc_match.start()] + " " + working[loc_match.end() :]

    parsed_date, working, explicit_date = _extract_date(working, today_local)
    start_t, end_t, working = _extract_times(working)

    # Clean leftover prepositions like trailing "due", "on", "at"
    title = re.sub(r"\b(due|on|at)\s*$", "", working, flags=re.IGNORECASE)
    title = re.sub(r"\s{2,}", " ", title).strip(" ,.-")
    if not title:
        title = text.strip()[:255]

    effective_date = parsed_date or today_local
    start_at: datetime | None = None
    end_at: datetime | None = None
    due_at: datetime | None = None
    all_day = False
    remind_at: datetime | None = None

    if item_type in (ItemType.ASSIGNMENT, ItemType.TASK):
        effective_t = start_t or time(23, 59)
        due_at = datetime.combine(effective_date, effective_t, tzinfo=tz)
        all_day = start_t is None
        candidate_remind = due_at - timedelta(hours=2)
        if candidate_remind > now_local:
            remind_at = candidate_remind
    else:
        if start_t is None:
            all_day = True
            start_at = datetime.combine(effective_date, time(0, 0), tzinfo=tz)
            end_at = datetime.combine(effective_date + timedelta(days=1), time(0, 0), tzinfo=tz)
        else:
            start_at = datetime.combine(effective_date, start_t, tzinfo=tz)
            end_at = (
                datetime.combine(effective_date, end_t, tzinfo=tz)
                if end_t is not None
                else start_at + timedelta(hours=1)
            )
            candidate_remind = start_at - timedelta(minutes=30)
            if candidate_remind > now_local:
                remind_at = candidate_remind

    confidence = 0.55
    if explicit_date:
        confidence += 0.25
    if start_t is not None:
        confidence += 0.15
    if course_name is not None:
        confidence += 0.05

    return ParsedNaturalLanguage(
        item=CalendarItemCreate(
            title=title[:255],
            item_type=item_type,
            priority=priority,
            start_at=start_at,
            end_at=end_at,
            due_at=due_at,
            all_day=all_day,
            timezone=tz_name,
            course_name=course_name,
            location=location,
            remind_at=remind_at,
        ),
        confidence=round(min(confidence, 1.0), 2),
    )

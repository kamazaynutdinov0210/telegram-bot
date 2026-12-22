from __future__ import annotations

from datetime import date, datetime
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.attachment import AttachmentPurpose
from app.models.calendar_item import (
    GoogleSyncStatus,
    ItemPriority,
    ItemStatus,
    ItemType,
)
from app.models.reminder import ReminderStatus


def validate_iana_timezone(tz: str) -> str:
    try:
        ZoneInfo(tz)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {tz}") from exc
    return tz


def validate_web_link(link: str | None) -> str | None:
    """Allow only absolute http(s) links: blocks javascript:/data: URLs (XSS on click)."""
    if link is None:
        return None
    link = link.strip()
    if not link:
        return None
    parsed = urlsplit(link)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Link must be an absolute http(s) URL.")
    return link


class UserUpdateRequest(BaseModel):
    timezone: str = Field(..., min_length=1, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str) -> str:
        return validate_iana_timezone(v)


class AttachmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_id: UUID
    display_name: str
    original_filename: str
    mime_type: str
    file_extension: str
    size_bytes: int
    created_at: datetime
    preview_url: str
    download_url: str
    purpose: AttachmentPurpose = AttachmentPurpose.REFERENCE


class ChecklistItem(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., min_length=1, max_length=255)
    done: bool = False


class ChecklistCreateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=255)


class CalendarItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    item_type: ItemType = ItemType.EVENT
    priority: ItemPriority = ItemPriority.MEDIUM
    start_at: datetime | None = None
    end_at: datetime | None = None
    due_at: datetime | None = None
    all_day: bool = False
    timezone: str | None = None
    course_name: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=255)
    remind_at: datetime | None = None
    release_at: datetime | None = None
    submission_link: str | None = Field(default=None, max_length=1024)
    notes: str | None = None
    checklist: list[ChecklistItem] = Field(default_factory=list)
    course_id: UUID | None = None
    project_id: UUID | None = None

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_iana_timezone(v)

    @field_validator("submission_link")
    @classmethod
    def _check_link(cls, v: str | None) -> str | None:
        return validate_web_link(v)


class RecurringItemCreate(CalendarItemCreate):
    recurrence_rule: str = Field(..., min_length=3, max_length=255)


class CalendarItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    item_type: ItemType | None = None
    priority: ItemPriority | None = None
    status: ItemStatus | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    due_at: datetime | None = None
    all_day: bool | None = None
    timezone: str | None = None
    course_name: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=255)
    remind_at: datetime | None = None
    release_at: datetime | None = None
    submission_link: str | None = Field(default=None, max_length=1024)
    notes: str | None = None
    checklist: list[ChecklistItem] | None = None
    course_id: UUID | None = None
    project_id: UUID | None = None

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_iana_timezone(v)

    @field_validator("submission_link")
    @classmethod
    def _check_link(cls, v: str | None) -> str | None:
        return validate_web_link(v)


class CalendarItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: str | None = None
    item_type: ItemType
    priority: ItemPriority
    status: ItemStatus
    start_at: datetime | None = None
    end_at: datetime | None = None
    due_at: datetime | None = None
    all_day: bool
    timezone: str
    course_name: str | None = None
    location: str | None = None
    release_at: datetime | None = None
    submission_link: str | None = None
    notes: str | None = None
    checklist: list[ChecklistItem] = Field(default_factory=list)
    course_id: UUID | None = None
    project_id: UUID | None = None
    grade: float | None = None
    max_grade: float | None = None
    grade_weight: float | None = None
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    series_id: UUID | None = None
    recurrence_rule: str | None = None
    is_exception: bool = False
    is_occurrence: bool = False
    is_sample: bool = False
    google_event_id: str | None = None
    google_sync_status: GoogleSyncStatus
    created_at: datetime
    updated_at: datetime
    attachments: list[AttachmentSummary] = Field(default_factory=list)


class NaturalLanguageParseRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)
    create: bool = False
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_iana_timezone(v)


class NaturalLanguageParseResponse(BaseModel):
    parsed: CalendarItemCreate
    confidence: float
    created_item: CalendarItemResponse | None = None


class ItemAttachmentGroup(BaseModel):
    item_id: UUID
    item_title: str
    item_type: ItemType
    attachments: list[AttachmentSummary] = Field(default_factory=list)


class DateDetailSummary(BaseModel):
    total: int
    events: int
    assignments: int
    exams: int
    tasks: int
    completed: int
    pending: int
    total_attachments: int


class ReminderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_id: UUID
    remind_at: datetime
    status: ReminderStatus
    channel: str


class DateDetailResponse(BaseModel):
    date: date
    timezone: str
    items: list[CalendarItemResponse] = Field(default_factory=list)
    attachments_by_item: list[ItemAttachmentGroup] = Field(default_factory=list)
    reminders: list[ReminderSummary] = Field(default_factory=list)
    summary: DateDetailSummary


class WorkspaceFileGroup(BaseModel):
    purpose: AttachmentPurpose
    attachments: list[AttachmentSummary] = Field(default_factory=list)


class WorkspaceProgress(BaseModel):
    total: int
    done: int
    percent: int


class AssignmentWorkspaceResponse(BaseModel):
    """Complete workspace for one assignment/event, reusing existing records."""

    item_id: UUID
    title: str
    item_type: ItemType
    course_name: str | None = None
    description: str | None = None
    release_at: datetime | None = None
    due_at: datetime | None = None
    priority: ItemPriority
    status: ItemStatus
    notes: str | None = None
    submission_link: str | None = None
    checklist: list[ChecklistItem] = Field(default_factory=list)
    progress: WorkspaceProgress
    files_by_purpose: list[WorkspaceFileGroup] = Field(default_factory=list)

"""Schemas for optional focus sessions."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.focus_session import FocusStatus


class FocusSettings(BaseModel):
    session_minutes: int = Field(default=25, ge=1, le=180)
    break_minutes: int = Field(default=5, ge=0, le=60)
    record_completed: bool = True


class FocusSettingsUpdate(BaseModel):
    session_minutes: int | None = Field(default=None, ge=1, le=180)
    break_minutes: int | None = Field(default=None, ge=0, le=60)
    record_completed: bool | None = None


class FocusStartRequest(BaseModel):
    item_id: UUID | None = None
    session_minutes: int | None = Field(default=None, ge=1, le=180)


class AttachmentBrief(BaseModel):
    id: UUID
    display_name: str
    file_extension: str
    download_url: str


class FocusSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    item_id: UUID | None
    item_title: str | None = None
    item_notes: str | None = None
    files: list[AttachmentBrief] = Field(default_factory=list)
    status: FocusStatus
    planned_minutes: int
    break_minutes: int
    started_at: datetime
    paused_at: datetime | None = None
    resumed_at: datetime | None = None
    ended_at: datetime | None = None
    elapsed_seconds: int = 0
    remaining_seconds: int = 0

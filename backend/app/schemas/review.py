"""Weekly review schemas."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReviewItem(BaseModel):
    id: UUID
    title: str
    date: datetime | None = None


class ReviewPreview(BaseModel):
    week_start: date
    week_end: date
    completed_count: int
    overdue: list[ReviewItem] = Field(default_factory=list)
    upcoming: list[ReviewItem] = Field(default_factory=list)
    unfinished_priorities: list[ReviewItem] = Field(default_factory=list)
    focus_minutes: int = 0
    habit_completions: int = 0
    workload_by_day: dict[str, int] = Field(default_factory=dict)
    note: str = "Based on your real ChronoMate data. Nothing is changed until you save."


class ReviewSaveRequest(BaseModel):
    week_start: date
    notes: str | None = None
    priorities: list[str] = Field(default_factory=list)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    week_start: date
    notes: str | None = None
    priorities: list[str] = Field(default_factory=list)
    created_at: datetime

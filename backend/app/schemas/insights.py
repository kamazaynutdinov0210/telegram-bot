"""Transparent insight schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DeadlineRisk(BaseModel):
    item_id: UUID
    title: str
    due_at: datetime
    hours_remaining: float
    estimated_hours: float
    available_hours: float
    risk_score: int
    level: str  # low | medium | high | critical
    explanation: str


class Suggestion(BaseModel):
    key: str
    kind: str
    title: str
    message: str
    action: str | None = None
    item_id: UUID | None = None


class SuggestionList(BaseModel):
    suggestions: list[Suggestion] = Field(default_factory=list)


class Summary(BaseModel):
    completed_this_week: int
    focus_minutes_this_week: int
    planned_blocks: int
    habit_completions: int
    overdue_count: int
    note: str = "Descriptive only — not a scientific productivity score."

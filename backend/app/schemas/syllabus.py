"""Syllabus import schemas — parse into reviewable drafts, never auto-create."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.calendar_item import ItemPriority, ItemType


class SyllabusCandidate(BaseModel):
    index: int
    title: str
    item_type: ItemType
    due_at: datetime | None = None
    course_name: str | None = None
    priority: ItemPriority = ItemPriority.MEDIUM
    description: str | None = None
    confidence: float
    warnings: list[str] = Field(default_factory=list)


class SyllabusPreview(BaseModel):
    filename: str
    candidates: list[SyllabusCandidate]
    skipped: int = 0
    warnings: list[str] = Field(default_factory=list)


class SyllabusImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidates: list[dict[str, Any]] = Field(..., min_length=1, max_length=100)

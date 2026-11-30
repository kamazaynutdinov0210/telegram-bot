"""Schemas for deadline intelligence (warnings, thresholds, dismissal)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.calendar_item import ItemType


class DeadlineSettings(BaseModel):
    enabled: bool = True
    upcoming_hours: dict[ItemType, int] = Field(
        default_factory=lambda: {
            ItemType.ASSIGNMENT: 48,
            ItemType.EXAM: 72,
            ItemType.TASK: 24,
            ItemType.EVENT: 12,
        }
    )
    cluster_window_hours: int = Field(default=24, ge=1, le=168)
    cluster_min_items: int = Field(default=3, ge=2, le=20)


class DeadlineSettingsUpdate(BaseModel):
    enabled: bool | None = None
    upcoming_hours: dict[ItemType, int] | None = None
    cluster_window_hours: int | None = Field(default=None, ge=1, le=168)
    cluster_min_items: int | None = Field(default=None, ge=2, le=20)


class DeadlineWarning(BaseModel):
    id: str
    kind: str  # upcoming | overdue | cluster
    item_id: UUID | None = None
    title: str
    due_at: datetime | None = None
    hours_until_due: float | None = None
    severity: str  # info | warning | critical
    message: str
    suggestions: list[str] = Field(default_factory=list)


class DeadlineAnalysis(BaseModel):
    generated_at: datetime
    timezone: str
    warnings: list[DeadlineWarning] = Field(default_factory=list)
    overdue: int = 0
    upcoming: int = 0
    clusters: int = 0


class DismissRequest(BaseModel):
    warning_id: str = Field(..., min_length=1, max_length=64)

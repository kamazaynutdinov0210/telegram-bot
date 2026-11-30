"""Daily planner schemas."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SuggestionRequest(BaseModel):
    plan_date: date
    task_ids: list[UUID] = Field(default_factory=list)
    durations: dict[UUID, int] = Field(default_factory=dict)  # minutes per item


class SuggestedBlock(BaseModel):
    item_id: UUID | None = None
    title: str
    start_at: datetime
    end_at: datetime
    duration_minutes: int
    reason: str


class UnscheduledItem(BaseModel):
    item_id: UUID
    title: str
    reason: str


class WorkloadSummary(BaseModel):
    available_hours: float
    scheduled_hours: float
    remaining_hours: float
    pressure: str  # low | medium | high
    warnings: list[str] = Field(default_factory=list)


class PlanSuggestion(BaseModel):
    plan_date: date
    timezone: str
    blocks: list[SuggestedBlock] = Field(default_factory=list)
    unscheduled: list[UnscheduledItem] = Field(default_factory=list)
    workload: WorkloadSummary


class TimeBlockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID | None = None
    item_id: UUID | None = None
    title: str
    start_at: datetime
    end_at: datetime
    source: str


class PlanResponse(BaseModel):
    plan_date: date
    notes: str | None = None
    blocks: list[TimeBlockResponse] = Field(default_factory=list)
    workload: WorkloadSummary


class BlockCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    start_at: datetime
    end_at: datetime
    item_id: UUID | None = None

    @field_validator("end_at")
    @classmethod
    def _after_start(cls, v: datetime, info) -> datetime:
        start = info.data.get("start_at")
        if start and v <= start:
            raise ValueError("end_at must be after start_at")
        return v


class PlanNotesUpdate(BaseModel):
    notes: str | None = None

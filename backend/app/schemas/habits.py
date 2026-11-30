"""Habit and routine schemas."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.habit import HabitFrequency, HabitStatus


class HabitCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=64)
    frequency_type: HabitFrequency = HabitFrequency.DAILY
    interval_days: int = Field(default=1, ge=1, le=365)
    target_count: int = Field(default=1, ge=1, le=100)
    reminder_times: list[str] = Field(default_factory=list)
    color: str = Field(default="indigo", max_length=32)
    notes: str | None = None

    @field_validator("reminder_times")
    @classmethod
    def _times(cls, values: list[str]) -> list[str]:
        import re
        pattern = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
        for value in values:
            if not pattern.match(value):
                raise ValueError("Reminder times must be HH:MM")
        return values


class HabitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=64)
    frequency_type: HabitFrequency | None = None
    interval_days: int | None = Field(default=None, ge=1, le=365)
    target_count: int | None = Field(default=None, ge=1, le=100)
    reminder_times: list[str] | None = None
    color: str | None = Field(default=None, max_length=32)
    status: HabitStatus | None = None
    vacation_mode: bool | None = None
    notes: str | None = None


class HabitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    category: str | None = None
    frequency_type: HabitFrequency
    interval_days: int
    target_count: int
    reminder_times: list[str] = Field(default_factory=list)
    color: str
    status: HabitStatus
    vacation_mode: bool
    notes: str | None = None
    today_count: int = 0
    streak: int = 0


class HabitLogRequest(BaseModel):
    log_date: date
    count: int = Field(default=1, ge=0, le=100)
    skipped: bool = False
    note: str | None = None


class HabitHeatmapDay(BaseModel):
    date: str
    count: int
    skipped: bool


class HabitStats(BaseModel):
    habit_id: UUID
    completion_rate_30d: float
    weekly_progress: float
    monthly_progress: float
    current_streak: int
    longest_streak: int
    missed_days: int
    skipped_days: int
    heatmap: list[HabitHeatmapDay] = Field(default_factory=list)


class RoutineStep(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    minutes: int = Field(default=0, ge=0, le=480)
    note: str | None = None


class RoutineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    description: str | None = None
    steps: list[RoutineStep] = Field(default_factory=list)


class RoutineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = None
    steps: list[RoutineStep] | None = None


class RoutineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    description: str | None = None
    steps: list[dict] = Field(default_factory=list)

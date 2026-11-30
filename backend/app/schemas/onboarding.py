"""Onboarding and availability schemas."""

from __future__ import annotations

import enum
import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class PlanningMode(enum.StrEnum):
    STUDENT = "student"
    PROFESSIONAL = "professional"
    PERSONAL = "personal"
    CREATOR = "creator"


class NotificationPrefs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reminders_enabled: bool = True
    daily_digest: bool = False
    weekly_review: bool = False
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def _time(cls, v: str | None) -> str | None:
        if v is not None and not _TIME_RE.match(v):
            raise ValueError("Time must be HH:MM")
        return v


def _validate_time(v: str) -> str:
    if not _TIME_RE.match(v):
        raise ValueError("Time must be HH:MM")
    return v


class OnboardingCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str = Field(..., min_length=1, max_length=64)
    language: str = Field(default="en", min_length=2, max_length=16)
    planning_mode: PlanningMode = PlanningMode.PERSONAL
    working_hours_start: str = "09:00"
    working_hours_end: str = "18:00"
    buffer_minutes: int = Field(default=15, ge=0, le=120)
    notification_prefs: NotificationPrefs = Field(default_factory=NotificationPrefs)
    dashboard_config: dict[str, str | bool] = Field(default_factory=dict)
    create_sample_data: bool = False

    @field_validator("working_hours_start", "working_hours_end")
    @classmethod
    def _time(cls, v: str) -> str:
        return _validate_time(v)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown IANA timezone") from exc
        return v


class OnboardingStatus(BaseModel):
    completed: bool
    timezone: str
    language: str
    planning_mode: PlanningMode | None = None
    working_hours_start: str
    working_hours_end: str
    buffer_minutes: int
    notification_prefs: NotificationPrefs
    dashboard_config: dict = Field(default_factory=dict)


class AvailabilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    working_hours_start: str | None = None
    working_hours_end: str | None = None
    buffer_minutes: int | None = Field(default=None, ge=0, le=120)
    notification_prefs: NotificationPrefs | None = None
    dashboard_config: dict[str, str | bool] | None = None

    @field_validator("working_hours_start", "working_hours_end")
    @classmethod
    def _time(cls, v: str | None) -> str | None:
        return _validate_time(v) if v is not None else None

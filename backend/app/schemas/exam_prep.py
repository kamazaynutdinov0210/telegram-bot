"""Exam preparation schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExamPrepRequest(BaseModel):
    exam_item_id: UUID
    sessions: int = Field(default=4, ge=1, le=20)
    minutes_per_session: int = Field(default=45, ge=10, le=240)
    days_before: int = Field(default=7, ge=1, le=60)


class StudyTaskDraft(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    due_at: datetime
    minutes: int = Field(default=45, ge=5, le=480)
    description: str | None = None


class ExamPrepDraft(BaseModel):
    exam_item_id: UUID
    exam_title: str
    exam_at: datetime | None = None
    course_name: str | None = None
    tasks: list[StudyTaskDraft] = Field(default_factory=list)
    note: str = "Review and edit this plan before approving. Nothing is created yet."


class ExamPlanApprove(BaseModel):
    exam_item_id: UUID
    title: str = Field(..., min_length=1, max_length=255)
    notes: str | None = None
    tasks: list[StudyTaskDraft] = Field(..., min_length=1, max_length=20)


class ExamPlanTask(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    due_at: datetime | None = None
    status: str
    description: str | None = None


class ExamPlanResponse(BaseModel):
    id: UUID
    exam_item_id: UUID
    title: str
    notes: str | None = None
    tasks: list[ExamPlanTask] = Field(default_factory=list)
    total: int = 0
    completed: int = 0
    percent: int = 0

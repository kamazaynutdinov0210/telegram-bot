"""Academic schemas: courses, semesters, and transparent grade calculation."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.calendar_item import ItemType


class SemesterCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    start_date: date
    end_date: date
    notes: str | None = None

    @field_validator("end_date")
    @classmethod
    def _valid_range(cls, v: date, info) -> date:
        start = info.data.get("start_date")
        if start and v < start:
            raise ValueError("end_date must be on or after start_date")
        return v


class SemesterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = None


class SemesterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    start_date: date
    end_date: date
    notes: str | None = None
    course_count: int = 0


class CourseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    code: str | None = Field(default=None, max_length=40)
    instructor: str | None = Field(default=None, max_length=120)
    description: str | None = None
    semester_id: UUID | None = None
    color: str = Field(default="indigo", max_length=32)
    notes: str | None = None
    grade_config: dict[str, float] = Field(default_factory=dict)

    @field_validator("grade_config")
    @classmethod
    def _weights(cls, v: dict[str, float]) -> dict[str, float]:
        for key, weight in v.items():
            if not key.strip() or weight < 0:
                raise ValueError("Invalid grade weight")
        return v


class CourseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    code: str | None = Field(default=None, max_length=40)
    instructor: str | None = Field(default=None, max_length=120)
    description: str | None = None
    semester_id: UUID | None = None
    color: str | None = Field(default=None, max_length=32)
    notes: str | None = None
    grade_config: dict[str, float] | None = None


class CourseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    semester_id: UUID | None = None
    name: str
    code: str | None = None
    instructor: str | None = None
    description: str | None = None
    color: str
    notes: str | None = None
    grade_config: dict[str, float] = Field(default_factory=dict)
    item_count: int = 0


class GradeUpdate(BaseModel):
    grade: float | None = Field(default=None, ge=0)
    max_grade: float | None = Field(default=None, gt=0)
    grade_weight: float | None = Field(default=None, ge=0)
    submitted_at: datetime | None = None

    @field_validator("grade")
    @classmethod
    def _within_max(cls, v: float | None, info) -> float | None:
        max_grade = info.data.get("max_grade")
        if v is not None and max_grade is not None and v > max_grade:
            raise ValueError("grade cannot exceed max_grade")
        return v


class GradeCategory(BaseModel):
    category: str
    weight: float
    earned: float
    possible: float
    percent: float | None


class GradeSummary(BaseModel):
    course_id: UUID
    course_name: str
    assessed_weight: float
    remaining_weight: float
    current_percent: float | None
    estimated_final_percent: float | None
    categories: list[GradeCategory] = Field(default_factory=list)
    note: str | None = None


class CourseItemSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    item_type: ItemType
    due_at: datetime | None = None
    status: str
    grade: float | None = None
    max_grade: float | None = None
    grade_weight: float | None = None
    attachments: int = 0


class CourseWorkspace(BaseModel):
    course: CourseResponse
    items: list[CourseItemSummary] = Field(default_factory=list)
    grades: GradeSummary | None = None

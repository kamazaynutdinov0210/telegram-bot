"""Project management schemas."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.project import ProjectStatus


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    status: ProjectStatus = ProjectStatus.ACTIVE
    priority: str = "medium"
    start_date: date | None = None
    target_date: date | None = None
    color: str = "indigo"
    notes: str | None = None


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    status: ProjectStatus | None = None
    priority: str | None = None
    start_date: date | None = None
    target_date: date | None = None
    color: str | None = None
    notes: str | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: str | None = None
    status: ProjectStatus
    priority: str
    start_date: date | None = None
    target_date: date | None = None
    color: str
    notes: str | None = None
    task_count: int = 0
    completed_tasks: int = 0
    milestone_count: int = 0
    progress: int = 0


class MilestoneCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    due_date: date | None = None


class MilestoneUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    due_date: date | None = None
    completed: bool | None = None


class MilestoneResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    due_date: date | None = None
    completed_at: str | None = None


class DependencyCreate(BaseModel):
    task_id: UUID
    depends_on_id: UUID

    @model_validator(mode="after")
    def _not_self(self):
        if self.task_id == self.depends_on_id:
            raise ValueError("A task cannot depend on itself")
        return self


class BlockedTask(BaseModel):
    task_id: UUID
    title: str
    waiting_on: list[str] = Field(default_factory=list)


class ProjectWorkspace(BaseModel):
    project: ProjectResponse
    milestones: list[MilestoneResponse] = Field(default_factory=list)
    tasks: list[dict] = Field(default_factory=list)
    blocked: list[BlockedTask] = Field(default_factory=list)

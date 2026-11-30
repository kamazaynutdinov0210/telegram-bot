"""Ownership-scoped project data access."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus
from app.models.project import Project, ProjectMilestone, TaskDependency


class ProjectRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_projects(self, user_id: UUID) -> list[Project]:
        return list(
            (
                await self.db.execute(
                    select(Project).where(Project.user_id == user_id).order_by(Project.title.asc())
                )
            ).scalars().all()
        )

    async def get_project(self, user_id: UUID, project_id: UUID) -> Project | None:
        return (
            await self.db.execute(
                select(Project).where(Project.id == project_id, Project.user_id == user_id)
            )
        ).scalar_one_or_none()

    async def project_items(self, user_id: UUID, project_id: UUID) -> list[CalendarItem]:
        return list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user_id,
                        CalendarItem.project_id == project_id,
                    ).order_by(CalendarItem.due_at.asc().nulls_last())
                )
            ).scalars().all()
        )

    async def milestones(self, user_id: UUID, project_id: UUID) -> list[ProjectMilestone]:
        return list(
            (
                await self.db.execute(
                    select(ProjectMilestone).where(
                        ProjectMilestone.user_id == user_id,
                        ProjectMilestone.project_id == project_id,
                    ).order_by(ProjectMilestone.due_date.asc().nulls_last())
                )
            ).scalars().all()
        )

    async def get_milestone(self, user_id: UUID, milestone_id: UUID) -> ProjectMilestone | None:
        return (
            await self.db.execute(
                select(ProjectMilestone).where(
                    ProjectMilestone.id == milestone_id,
                    ProjectMilestone.user_id == user_id,
                )
            )
        ).scalar_one_or_none()

    async def dependencies(self, user_id: UUID) -> list[TaskDependency]:
        return list(
            (
                await self.db.execute(
                    select(TaskDependency).where(TaskDependency.user_id == user_id)
                )
            ).scalars().all()
        )

    async def get_dependency(self, user_id: UUID, task_id: UUID) -> TaskDependency | None:
        return (
            await self.db.execute(
                select(TaskDependency).where(
                    TaskDependency.user_id == user_id,
                    TaskDependency.task_id == task_id,
                )
            )
        ).scalar_one_or_none()

    async def item_counts(self, user_id: UUID, project_id: UUID) -> tuple[int, int]:
        rows = await self.project_items(user_id, project_id)
        total = len(rows)
        done = sum(
            1 for item in rows
            if item.status in (ItemStatus.COMPLETED, ItemStatus.CANCELLED)
        )
        return total, done

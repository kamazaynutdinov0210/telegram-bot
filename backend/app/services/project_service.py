"""Project management with ownership-safe dependencies and cycle prevention."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus
from app.models.project import Project, ProjectMilestone, TaskDependency
from app.models.user import User
from app.repositories.project_repo import ProjectRepository
from app.schemas.projects import (
    BlockedTask,
    DependencyCreate,
    MilestoneCreate,
    MilestoneResponse,
    MilestoneUpdate,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    ProjectWorkspace,
)


class ProjectService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ProjectRepository(db)

    # -------------------------------------------------------------- projects
    async def create_project(self, user: User, payload: ProjectCreate) -> ProjectResponse:
        project = Project(user_id=user.id, **payload.model_dump())
        self.db.add(project)
        await self.db.commit()
        return await self._response(user, project)

    async def list_projects(self, user: User) -> list[ProjectResponse]:
        return [await self._response(user, p) for p in await self.repo.list_projects(user.id)]

    async def get_project(self, user: User, project_id: UUID) -> Project:
        project = await self.repo.get_project(user.id, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        return project

    async def _response(self, user: User, project: Project) -> ProjectResponse:
        total, done = await self.repo.item_counts(user.id, project.id)
        milestones = await self.repo.milestones(user.id, project.id)
        return ProjectResponse(
            id=project.id,
            user_id=project.user_id,
            title=project.title,
            description=project.description,
            status=project.status,
            priority=project.priority,
            start_date=project.start_date,
            target_date=project.target_date,
            color=project.color,
            notes=project.notes,
            task_count=total,
            completed_tasks=done,
            milestone_count=len(milestones),
            progress=round(done / total * 100) if total else 0,
        )

    async def update_project(
        self,
        user: User,
        project_id: UUID,
        payload: ProjectUpdate,
    ) -> ProjectResponse:
        project = await self.get_project(user, project_id)
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(project, key, value)
        await self.db.commit()
        return await self._response(user, project)

    async def delete_project(self, user: User, project_id: UUID) -> None:
        project = await self.get_project(user, project_id)
        await self.db.delete(project)
        await self.db.commit()

    # ------------------------------------------------------------ milestones
    async def add_milestone(
        self,
        user: User,
        project_id: UUID,
        payload: MilestoneCreate,
    ) -> MilestoneResponse:
        project = await self.get_project(user, project_id)
        milestone = ProjectMilestone(
            user_id=user.id,
            project_id=project.id,
            title=payload.title,
            due_date=payload.due_date,
        )
        self.db.add(milestone)
        await self.db.commit()
        return MilestoneResponse.model_validate(milestone)

    async def update_milestone(
        self,
        user: User,
        milestone_id: UUID,
        payload: MilestoneUpdate,
    ) -> MilestoneResponse:
        milestone = await self.repo.get_milestone(user.id, milestone_id)
        if not milestone:
            raise HTTPException(status_code=404, detail="Milestone not found.")
        data = payload.model_dump(exclude_unset=True)
        if data.pop("completed", None) is True:
            milestone.completed_at = datetime.now(UTC)
        for key, value in data.items():
            setattr(milestone, key, value)
        await self.db.commit()
        return MilestoneResponse(
            id=milestone.id,
            project_id=milestone.project_id,
            title=milestone.title,
            due_date=milestone.due_date,
            completed_at=milestone.completed_at.isoformat() if milestone.completed_at else None,
        )

    # ----------------------------------------------------------- dependencies
    async def _owned_item(self, user: User, item_id: UUID) -> CalendarItem:
        item = (
            await self.db.execute(
                select(CalendarItem).where(
                    CalendarItem.id == item_id, CalendarItem.user_id == user.id
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail="Task not found.")
        return item

    async def add_dependency(self, user: User, payload: DependencyCreate) -> None:
        await self._owned_item(user, payload.task_id)
        await self._owned_item(user, payload.depends_on_id)
        if await self.repo.get_dependency(user.id, payload.task_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This task already has a dependency.",
            )

        # Cycle check: does depends_on (transitively) already depend on task?
        graph: dict[UUID, UUID] = {}
        for dep in await self.repo.dependencies(user.id):
            graph[dep.task_id] = dep.depends_on_id
        cursor = payload.depends_on_id
        seen: set[UUID] = set()
        while cursor in graph and cursor not in seen:
            seen.add(cursor)
            cursor = graph[cursor]
            if cursor == payload.task_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Dependency cycle detected.",
                )

        self.db.add(
            TaskDependency(
                user_id=user.id,
                task_id=payload.task_id,
                depends_on_id=payload.depends_on_id,
            )
        )
        await self.db.commit()

    async def remove_dependency(self, user: User, task_id: UUID) -> None:
        dep = await self.repo.get_dependency(user.id, task_id)
        if not dep:
            raise HTTPException(status_code=404, detail="Dependency not found.")
        await self.db.delete(dep)
        await self.db.commit()

    # -------------------------------------------------------------- workspace
    async def workspace(self, user: User, project_id: UUID) -> ProjectWorkspace:
        project = await self.get_project(user, project_id)
        items = await self.repo.project_items(user.id, project_id)
        milestones = await self.repo.milestones(user.id, project_id)
        deps = await self.repo.dependencies(user.id)
        item_map = {item.id: item for item in items}
        blocked: list[BlockedTask] = []
        for dep in deps:
            task = item_map.get(dep.task_id)
            prerequisite = item_map.get(dep.depends_on_id)
            if task is None or prerequisite is None:
                continue
            if prerequisite.status not in (ItemStatus.COMPLETED, ItemStatus.CANCELLED):
                blocked.append(
                    BlockedTask(
                        task_id=task.id,
                        title=task.title,
                        waiting_on=[prerequisite.title],
                    )
                )
        return ProjectWorkspace(
            project=await self._response(user, project),
            milestones=[
                MilestoneResponse(
                    id=m.id,
                    project_id=m.project_id,
                    title=m.title,
                    due_date=m.due_date,
                    completed_at=m.completed_at.isoformat() if m.completed_at else None,
                )
                for m in milestones
            ],
            tasks=[
                {
                    "id": str(item.id),
                    "title": item.title,
                    "status": item.status.value,
                    "due_at": item.due_at.isoformat() if item.due_at else None,
                    "priority": item.priority.value,
                }
                for item in items
            ],
            blocked=blocked,
        )


__all__ = ["ProjectService"]

"""Exam preparation: generate reviewable study drafts, then approve into real tasks."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import CalendarItem, ItemStatus, ItemType
from app.models.exam_prep import ExamPlan
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.calendar import CalendarItemCreate
from app.schemas.exam_prep import (
    ExamPlanApprove,
    ExamPlanResponse,
    ExamPlanTask,
    ExamPrepDraft,
    ExamPrepRequest,
    StudyTaskDraft,
)
from app.services.calendar_service import CalendarService


class ExamPrepService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.items = CalendarItemRepository(db)
        self.calendar = CalendarService(db, settings)

    async def _owned_exam(self, user: User, exam_id: UUID) -> CalendarItem:
        exam = await self.items.get_owned(user.id, exam_id)
        if exam is None or exam.item_type != ItemType.EXAM:
            raise HTTPException(status_code=404, detail="Exam not found.")
        return exam

    async def suggest(self, user: User, payload: ExamPrepRequest) -> ExamPrepDraft:
        exam = await self._owned_exam(user, payload.exam_item_id)
        exam_at = (
            exam.start_at
            or exam.due_at
            or datetime.now(UTC) + timedelta(days=payload.days_before)
        )
        start = exam_at - timedelta(days=payload.days_before)
        span = max(timedelta(hours=1), exam_at - start)
        step = span / (payload.sessions + 1)
        subject = exam.course_name or exam.title

        tasks = [
            StudyTaskDraft(
                title=f"Revise {subject} — session {i + 1}",
                due_at=start + step * (i + 1),
                minutes=payload.minutes_per_session,
                description=f"Preparation for {exam.title}",
            )
            for i in range(payload.sessions)
        ]
        return ExamPrepDraft(
            exam_item_id=exam.id,
            exam_title=exam.title,
            exam_at=exam_at,
            course_name=exam.course_name,
            tasks=tasks,
        )

    async def approve(self, user: User, payload: ExamPlanApprove) -> ExamPlanResponse:
        exam = await self._owned_exam(user, payload.exam_item_id)
        existing = (
            await self.db.execute(
                select(ExamPlan).where(
                    ExamPlan.user_id == user.id,
                    ExamPlan.exam_item_id == exam.id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=409,
                detail="An approved plan already exists for this exam.",
            )

        plan = ExamPlan(
            user_id=user.id,
            exam_item_id=exam.id,
            title=payload.title,
            notes=payload.notes,
        )
        self.db.add(plan)
        await self.db.flush()

        for draft in payload.tasks:
            created = await self.calendar.create_item(
                user,
                CalendarItemCreate(
                    title=draft.title,
                    description=draft.description,
                    item_type=ItemType.TASK,
                    due_at=draft.due_at,
                    priority=exam.priority,
                    course_name=exam.course_name,
                ),
            )
            task = await self.items.get_owned(user.id, created.id)
            if task:
                task.exam_plan_id = plan.id
                await self.db.flush()

        await self.db.commit()
        return await self.get_plan(user, exam.id)

    async def get_plan(self, user: User, exam_id: UUID) -> ExamPlanResponse:
        plan = (
            await self.db.execute(
                select(ExamPlan).where(
                    ExamPlan.user_id == user.id,
                    ExamPlan.exam_item_id == exam_id,
                )
            )
        ).scalar_one_or_none()
        if plan is None:
            raise HTTPException(status_code=404, detail="Exam plan not found.")
        tasks = list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user.id,
                        CalendarItem.exam_plan_id == plan.id,
                    ).order_by(CalendarItem.due_at.asc().nulls_last())
                )
            ).scalars().all()
        )
        done = sum(1 for t in tasks if t.status in (ItemStatus.COMPLETED, ItemStatus.CANCELLED))
        return ExamPlanResponse(
            id=plan.id,
            exam_item_id=plan.exam_item_id,
            title=plan.title,
            notes=plan.notes,
            tasks=[
                ExamPlanTask(
                    id=t.id,
                    title=t.title,
                    due_at=t.due_at,
                    status=t.status.value,
                    description=t.description,
                )
                for t in tasks
            ],
            total=len(tasks),
            completed=done,
            percent=round(done / len(tasks) * 100) if tasks else 0,
        )


__all__ = ["ExamPrepService"]

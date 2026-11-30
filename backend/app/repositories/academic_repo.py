"""Ownership-scoped data access for semesters and courses."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.academic import Course, Semester
from app.models.calendar_item import CalendarItem


class AcademicRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ------------------------------------------------------------ semesters
    async def list_semesters(self, user_id: UUID) -> list[Semester]:
        rows = (
            await self.db.execute(
                select(Semester)
                .where(Semester.user_id == user_id)
                .order_by(Semester.start_date.desc())
            )
        ).scalars().all()
        result = []
        for semester in rows:
            count = await self.db.scalar(
                select(func.count(Course.id)).where(Course.semester_id == semester.id)
            )
            semester.course_count = int(count or 0)  # type: ignore[attr-defined]
            result.append(semester)
        return result

    async def get_semester(self, user_id: UUID, semester_id: UUID) -> Semester | None:
        return (
            await self.db.execute(
                select(Semester).where(
                    Semester.id == semester_id, Semester.user_id == user_id
                )
            )
        ).scalar_one_or_none()

    # -------------------------------------------------------------- courses
    async def list_courses(
        self,
        user_id: UUID,
        *,
        semester_id: UUID | None = None,
    ) -> list[Course]:
        stmt = select(Course).where(Course.user_id == user_id)
        if semester_id:
            stmt = stmt.where(Course.semester_id == semester_id)
        rows = (await self.db.execute(stmt.order_by(Course.name.asc()))).scalars().all()
        for course in rows:
            count = await self.db.scalar(
                select(func.count(CalendarItem.id)).where(CalendarItem.course_id == course.id)
            )
            course.item_count = int(count or 0)  # type: ignore[attr-defined]
        return rows

    async def get_course(self, user_id: UUID, course_id: UUID) -> Course | None:
        return (
            await self.db.execute(
                select(Course).where(Course.id == course_id, Course.user_id == user_id)
            )
        ).scalar_one_or_none()

    async def course_items(self, user_id: UUID, course_id: UUID) -> list[CalendarItem]:
        return list(
            (
                await self.db.execute(
                    select(CalendarItem)
                    .options(selectinload(CalendarItem.attachments))
                    .where(
                        CalendarItem.user_id == user_id,
                        CalendarItem.course_id == course_id,
                    )
                    .order_by(CalendarItem.due_at.asc().nulls_last())
                )
            ).scalars().all()
        )

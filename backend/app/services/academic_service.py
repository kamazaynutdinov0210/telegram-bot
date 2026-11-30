"""Academic service: semesters, courses, workspace and transparent grades."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.academic import Course, Semester
from app.models.calendar_item import CalendarItem, ItemStatus, ItemType
from app.models.user import User
from app.repositories.academic_repo import AcademicRepository
from app.schemas.academic import (
    CourseCreate,
    CourseItemSummary,
    CourseResponse,
    CourseUpdate,
    CourseWorkspace,
    GradeCategory,
    GradeSummary,
    GradeUpdate,
    SemesterCreate,
    SemesterResponse,
    SemesterUpdate,
)

DEFAULT_WEIGHTS = {"assignments": 50.0, "exams": 50.0}


class AcademicService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AcademicRepository(db)

    # ------------------------------------------------------------ semesters
    async def create_semester(self, user: User, payload: SemesterCreate) -> SemesterResponse:
        semester = Semester(user_id=user.id, **payload.model_dump())
        self.db.add(semester)
        await self.db.commit()
        return SemesterResponse.model_validate(semester)

    async def list_semesters(self, user: User) -> list[SemesterResponse]:
        return [SemesterResponse.model_validate(s) for s in await self.repo.list_semesters(user.id)]

    async def update_semester(
        self,
        user: User,
        semester_id: UUID,
        payload: SemesterUpdate,
    ) -> SemesterResponse:
        semester = await self.repo.get_semester(user.id, semester_id)
        if not semester:
            raise HTTPException(status_code=404, detail="Semester not found.")
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(semester, key, value)
        await self.db.commit()
        return SemesterResponse.model_validate(semester)

    async def delete_semester(self, user: User, semester_id: UUID) -> None:
        semester = await self.repo.get_semester(user.id, semester_id)
        if not semester:
            raise HTTPException(status_code=404, detail="Semester not found.")
        await self.db.delete(semester)
        await self.db.commit()

    # -------------------------------------------------------------- courses
    async def create_course(self, user: User, payload: CourseCreate) -> CourseResponse:
        data = payload.model_dump()
        if data.get("semester_id") and not await self.repo.get_semester(
            user.id, data["semester_id"]
        ):
            raise HTTPException(status_code=404, detail="Semester not found.")
        course = Course(user_id=user.id, **data)
        self.db.add(course)
        await self.db.commit()
        return CourseResponse.model_validate(course)

    async def list_courses(
        self,
        user: User,
        semester_id: UUID | None = None,
    ) -> list[CourseResponse]:
        rows = await self.repo.list_courses(user.id, semester_id=semester_id)
        return [CourseResponse.model_validate(c) for c in rows]

    async def get_course(self, user: User, course_id: UUID) -> Course:
        course = await self.repo.get_course(user.id, course_id)
        if not course:
            raise HTTPException(status_code=404, detail="Course not found.")
        return course

    async def update_course(
        self,
        user: User,
        course_id: UUID,
        payload: CourseUpdate,
    ) -> CourseResponse:
        course = await self.get_course(user, course_id)
        data = payload.model_dump(exclude_unset=True)
        if data.get("semester_id") and not await self.repo.get_semester(
            user.id, data["semester_id"]
        ):
            raise HTTPException(status_code=404, detail="Semester not found.")
        for key, value in data.items():
            setattr(course, key, value)
        await self.db.commit()
        return CourseResponse.model_validate(course)

    async def delete_course(self, user: User, course_id: UUID) -> None:
        course = await self.get_course(user, course_id)
        await self.db.delete(course)
        await self.db.commit()

    async def workspace(self, user: User, course_id: UUID) -> CourseWorkspace:
        course = await self.get_course(user, course_id)
        items = await self.repo.course_items(user.id, course_id)
        summaries = [
            CourseItemSummary(
                id=item.id,
                title=item.title,
                item_type=item.item_type,
                due_at=item.due_at,
                status=item.status.value,
                grade=float(item.grade) if item.grade is not None else None,
                max_grade=float(item.max_grade) if item.max_grade is not None else None,
                grade_weight=float(item.grade_weight) if item.grade_weight is not None else None,
                attachments=sum(1 for a in item.attachments if not a.is_deleted),
            )
            for item in items
        ]
        return CourseWorkspace(
            course=CourseResponse.model_validate(course),
            items=summaries,
            grades=self.calculate_grades(course, items),
        )

    # --------------------------------------------------------------- grades
    @staticmethod
    def _category_for(item: CalendarItem) -> str:
        return {
            ItemType.EXAM: "exams",
            ItemType.ASSIGNMENT: "assignments",
            ItemType.TASK: "assignments",
            ItemType.EVENT: "other",
        }.get(item.item_type, "other")

    @staticmethod
    def calculate_grades(course: Course, items: list[CalendarItem]) -> GradeSummary:
        config = course.grade_config or DEFAULT_WEIGHTS
        totals: dict[str, dict[str, float]] = {}
        for category, weight in config.items():
            totals[category] = {"weight": float(weight), "earned": 0.0, "possible": 0.0}

        for item in items:
            if item.grade is None or not item.max_grade:
                continue
            category = AcademicService._category_for(item)
            if category not in totals:
                continue
            item_weight = float(item.grade_weight or 100) / 100
            earned = (float(item.grade) / float(item.max_grade)) * 100
            totals[category]["earned"] += earned * item_weight
            totals[category]["possible"] += 100 * item_weight

        categories: list[GradeCategory] = []
        weighted_earned = 0.0
        assessed_weight = 0.0
        for category, values in totals.items():
            if values["possible"] == 0:
                categories.append(GradeCategory(
                    category=category, weight=values["weight"], earned=0, possible=0, percent=None
                ))
                continue
            percent = values["earned"] / values["possible"] * 100
            portion = min(values["weight"], values["weight"] * values["possible"] / 100)
            assessed_weight += portion
            weighted_earned += percent / 100 * portion
            categories.append(GradeCategory(
                category=category,
                weight=values["weight"],
                earned=round(values["earned"], 1),
                possible=round(values["possible"], 1),
                percent=round(percent, 1),
            ))

        total_weight = sum(float(w) for w in config.values()) or 100
        current = (weighted_earned / assessed_weight * 100) if assessed_weight else None
        return GradeSummary(
            course_id=course.id,
            course_name=course.name,
            assessed_weight=round(min(assessed_weight, total_weight), 1),
            remaining_weight=round(max(0, total_weight - assessed_weight), 1),
            current_percent=round(current, 1) if current is not None else None,
            estimated_final_percent=round(current, 1) if current is not None else None,
            categories=categories,
            note=(
                "Estimated final assumes remaining work earns the same percentage "
                "as assessed work. Configure weights per institution."
            ),
        )

    async def update_grade(
        self,
        user: User,
        item_id: UUID,
        payload: GradeUpdate,
    ) -> CourseItemSummary:
        item = (
            await self.db.execute(
                select(CalendarItem).where(
                    CalendarItem.id == item_id, CalendarItem.user_id == user.id
                )
            )
        ).scalar_one_or_none()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found.")
        data = payload.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(item, key, value)
        if payload.submitted_at and item.status == ItemStatus.PENDING:
            item.status = ItemStatus.COMPLETED
            item.completed_at = datetime.now(UTC)
        await self.db.commit()
        return CourseItemSummary(
            id=item.id,
            title=item.title,
            item_type=item.item_type,
            due_at=item.due_at,
            status=item.status.value,
            grade=float(item.grade) if item.grade is not None else None,
            max_grade=float(item.max_grade) if item.max_grade is not None else None,
            grade_weight=float(item.grade_weight) if item.grade_weight is not None else None,
            attachments=0,
        )


__all__ = ["AcademicService"]

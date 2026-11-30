"""Academic API: semesters, courses, workspace and grades."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.academic import (
    CourseCreate,
    CourseItemSummary,
    CourseResponse,
    CourseUpdate,
    CourseWorkspace,
    GradeSummary,
    GradeUpdate,
    SemesterCreate,
    SemesterResponse,
    SemesterUpdate,
)
from app.services.academic_service import AcademicService

router = APIRouter(tags=["academic"])


def _service(db: AsyncSession) -> AcademicService:
    return AcademicService(db)


# ------------------------------------------------------------- semesters
@router.get("/semesters", response_model=list[SemesterResponse])
async def list_semesters(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SemesterResponse]:
    return await _service(db).list_semesters(current_user)


@router.post("/semesters", response_model=SemesterResponse, status_code=201)
async def create_semester(
    body: SemesterCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SemesterResponse:
    return await _service(db).create_semester(current_user, body)


@router.patch("/semesters/{semester_id}", response_model=SemesterResponse)
async def update_semester(
    semester_id: UUID,
    body: SemesterUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SemesterResponse:
    return await _service(db).update_semester(current_user, semester_id, body)


@router.delete("/semesters/{semester_id}", status_code=204)
async def delete_semester(
    semester_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service(db).delete_semester(current_user, semester_id)


# ---------------------------------------------------------------- courses
@router.get("/courses", response_model=list[CourseResponse])
async def list_courses(
    semester_id: UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CourseResponse]:
    return await _service(db).list_courses(current_user, semester_id)


@router.post("/courses", response_model=CourseResponse, status_code=201)
async def create_course(
    body: CourseCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseResponse:
    return await _service(db).create_course(current_user, body)


@router.get("/courses/{course_id}", response_model=CourseWorkspace)
async def get_course(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseWorkspace:
    return await _service(db).workspace(current_user, course_id)


@router.patch("/courses/{course_id}", response_model=CourseResponse)
async def update_course(
    course_id: UUID,
    body: CourseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseResponse:
    return await _service(db).update_course(current_user, course_id, body)


@router.delete("/courses/{course_id}", status_code=204)
async def delete_course(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service(db).delete_course(current_user, course_id)


@router.get("/courses/{course_id}/grades", response_model=GradeSummary)
async def get_grades(
    course_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GradeSummary:
    service = _service(db)
    course = await service.get_course(current_user, course_id)
    items = await service.repo.course_items(current_user.id, course_id)
    return service.calculate_grades(course, items)


@router.patch("/items/{item_id}/grade", response_model=CourseItemSummary)
async def update_grade(
    item_id: UUID,
    body: GradeUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseItemSummary:
    return await _service(db).update_grade(current_user, item_id, body)

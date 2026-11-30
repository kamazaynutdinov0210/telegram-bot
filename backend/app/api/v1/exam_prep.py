"""Exam preparation API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.exam_prep import (
    ExamPlanApprove,
    ExamPlanResponse,
    ExamPrepDraft,
    ExamPrepRequest,
)
from app.services.exam_prep_service import ExamPrepService

router = APIRouter(prefix="/exam-prep", tags=["exam-prep"])


def _service(db: AsyncSession, settings: Settings) -> ExamPrepService:
    return ExamPrepService(db, settings)


@router.post("/suggest", response_model=ExamPrepDraft)
async def suggest_exam_plan(
    body: ExamPrepRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamPrepDraft:
    return await _service(db, settings).suggest(current_user, body)


@router.post("/approve", response_model=ExamPlanResponse)
async def approve_exam_plan(
    body: ExamPlanApprove,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamPlanResponse:
    return await _service(db, settings).approve(current_user, body)


@router.get("/{exam_item_id}", response_model=ExamPlanResponse)
async def get_exam_plan(
    exam_item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ExamPlanResponse:
    return await _service(db, settings).get_plan(current_user, exam_item_id)

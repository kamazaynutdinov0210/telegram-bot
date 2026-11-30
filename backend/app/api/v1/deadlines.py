"""Deadline intelligence API: analysis, thresholds, and dismissal."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.deadline import (
    DeadlineAnalysis,
    DeadlineSettings,
    DeadlineSettingsUpdate,
    DismissRequest,
)
from app.services.deadline_service import DeadlineService

router = APIRouter(prefix="/deadlines", tags=["deadlines"])


@router.get("/analysis", response_model=DeadlineAnalysis)
async def get_analysis(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeadlineAnalysis:
    """Return upcoming/overdue warnings and deadline clusters (read-only)."""
    return await DeadlineService(db).analyze(current_user)


@router.get("/settings", response_model=DeadlineSettings)
async def get_settings(current_user: User = Depends(get_current_user)) -> DeadlineSettings:
    return DeadlineService.get_settings(current_user)


@router.patch("/settings", response_model=DeadlineSettings)
async def update_settings(
    body: DeadlineSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeadlineSettings:
    return await DeadlineService(db).update_settings(current_user, body)


@router.post("/dismiss", status_code=204)
async def dismiss_warning(
    body: DismissRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await DeadlineService(db).dismiss(current_user, body.warning_id)

"""Insights API: deadline risk, suggestions, summary."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.insights import DeadlineRisk, SuggestionList, Summary
from app.services.insights_service import InsightsService

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/deadline-risk", response_model=list[DeadlineRisk])
async def deadline_risk(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DeadlineRisk]:
    return await InsightsService(db).deadline_risks(current_user)


@router.get("/suggestions", response_model=SuggestionList)
async def suggestions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SuggestionList:
    return await InsightsService(db).suggestions(current_user)


@router.post("/suggestions/{key}/dismiss", status_code=204)
async def dismiss_suggestion(
    key: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await InsightsService(db).dismiss(current_user, key)


@router.get("/summary", response_model=Summary)
async def summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Summary:
    return await InsightsService(db).summary(current_user)

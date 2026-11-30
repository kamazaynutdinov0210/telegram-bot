"""Daily planner API."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.planner import (
    BlockCreate,
    PlanResponse,
    PlanSuggestion,
    SuggestionRequest,
)
from app.services.scheduling_engine import SchedulingEngine

router = APIRouter(prefix="/planner", tags=["planner"])


def _service(db: AsyncSession, settings: Settings) -> SchedulingEngine:
    return SchedulingEngine(db, settings)


@router.post("/suggest", response_model=PlanSuggestion)
async def suggest_plan(
    body: SuggestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PlanSuggestion:
    return await _service(db, settings).suggest(current_user, body)


@router.post("/apply", response_model=PlanResponse)
async def apply_plan(
    body: SuggestionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PlanResponse:
    return await _service(db, settings).apply_suggestion(current_user, body)


@router.get("/plans/{target_date}", response_model=PlanResponse)
async def get_plan(
    target_date: date,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PlanResponse:
    return await _service(db, settings).get_plan(current_user, target_date)


@router.post("/plans/{target_date}/blocks", response_model=PlanResponse)
async def create_block(
    target_date: date,
    body: BlockCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PlanResponse:
    return await _service(db, settings).create_block(current_user, target_date, body)


@router.delete("/plans/{target_date}/blocks/{block_id}", response_model=PlanResponse)
async def delete_block(
    target_date: date,
    block_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PlanResponse:
    return await _service(db, settings).delete_block(current_user, block_id, target_date)

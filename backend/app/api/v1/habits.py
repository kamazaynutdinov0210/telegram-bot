"""Habits and routines API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.habits import (
    HabitCreate,
    HabitLogRequest,
    HabitResponse,
    HabitStats,
    HabitUpdate,
    RoutineCreate,
    RoutineResponse,
    RoutineUpdate,
)
from app.services.habit_service import HabitService

router = APIRouter(tags=["habits"])


@router.get("/habits", response_model=list[HabitResponse])
async def list_habits(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[HabitResponse]:
    return await HabitService(db).list_habits(current_user)


@router.post("/habits", response_model=HabitResponse, status_code=201)
async def create_habit(
    body: HabitCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HabitResponse:
    return await HabitService(db).create_habit(current_user, body)


@router.patch("/habits/{habit_id}", response_model=HabitResponse)
async def update_habit(
    habit_id: UUID,
    body: HabitUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HabitResponse:
    return await HabitService(db).update_habit(current_user, habit_id, body)


@router.delete("/habits/{habit_id}", status_code=204)
async def delete_habit(
    habit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await HabitService(db).delete_habit(current_user, habit_id)


@router.post("/habits/{habit_id}/log", response_model=HabitResponse)
async def log_habit(
    habit_id: UUID,
    body: HabitLogRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HabitResponse:
    return await HabitService(db).log(current_user, habit_id, body)


@router.get("/habits/{habit_id}/stats", response_model=HabitStats)
async def habit_stats(
    habit_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HabitStats:
    return await HabitService(db).stats(current_user, habit_id)


@router.get("/routines", response_model=list[RoutineResponse])
async def list_routines(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[RoutineResponse]:
    return await HabitService(db).list_routines(current_user)


@router.post("/routines", response_model=RoutineResponse, status_code=201)
async def create_routine(
    body: RoutineCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoutineResponse:
    return await HabitService(db).create_routine(current_user, body)


@router.patch("/routines/{routine_id}", response_model=RoutineResponse)
async def update_routine(
    routine_id: UUID,
    body: RoutineUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoutineResponse:
    return await HabitService(db).update_routine(current_user, routine_id, body)


@router.delete("/routines/{routine_id}", status_code=204)
async def delete_routine(
    routine_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await HabitService(db).delete_routine(current_user, routine_id)

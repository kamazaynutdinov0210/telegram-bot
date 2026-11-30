"""Focus mode API: sessions, settings and history."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.focus import (
    FocusSessionResponse,
    FocusSettings,
    FocusSettingsUpdate,
    FocusStartRequest,
)
from app.services.focus_service import FocusService

router = APIRouter(prefix="/focus", tags=["focus"])


def _service(db: AsyncSession, settings: Settings) -> FocusService:
    return FocusService(db, settings)


@router.get("/active", response_model=FocusSessionResponse | None)
async def get_active(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse | None:
    return await _service(db, settings).get_active(current_user)


@router.post("/start", response_model=FocusSessionResponse)
async def start_focus(
    body: FocusStartRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse:
    return await _service(db, settings).start(
        current_user,
        item_id=body.item_id,
        session_minutes=body.session_minutes,
    )


@router.get("/history", response_model=list[FocusSessionResponse])
async def get_history(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[FocusSessionResponse]:
    return await _service(db, settings).history(current_user, limit=limit)


@router.get("/settings", response_model=FocusSettings)
async def get_focus_settings(
    current_user: User = Depends(get_current_user),
) -> FocusSettings:
    return FocusService.get_settings(current_user)


@router.patch("/settings", response_model=FocusSettings)
async def update_focus_settings(
    body: FocusSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSettings:
    return await _service(db, settings).update_settings(current_user, body)


@router.post("/{session_id}/pause", response_model=FocusSessionResponse)
async def pause_focus(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse:
    return await _service(db, settings).pause(current_user, session_id)


@router.post("/{session_id}/resume", response_model=FocusSessionResponse)
async def resume_focus(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse:
    return await _service(db, settings).resume(current_user, session_id)


@router.post("/{session_id}/finish", response_model=FocusSessionResponse)
async def finish_focus(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse:
    return await _service(db, settings).finish(current_user, session_id)


@router.post("/{session_id}/cancel", response_model=FocusSessionResponse)
async def cancel_focus(
    session_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FocusSessionResponse:
    return await _service(db, settings).cancel(current_user, session_id)

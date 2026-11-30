"""Onboarding and availability API."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.onboarding import (
    AvailabilityUpdate,
    OnboardingCompleteRequest,
    OnboardingStatus,
)
from app.services.onboarding_service import OnboardingService

router = APIRouter(tags=["onboarding"])


def _service(db: AsyncSession, settings: Settings) -> OnboardingService:
    return OnboardingService(db, settings)


@router.get("/onboarding/status", response_model=OnboardingStatus)
async def get_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStatus:
    return _service(db, settings).status(current_user)


@router.post("/onboarding/complete", response_model=OnboardingStatus)
async def complete_onboarding(
    body: OnboardingCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStatus:
    return await _service(db, settings).complete(current_user, body)


@router.get("/availability", response_model=OnboardingStatus)
async def get_availability(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStatus:
    return _service(db, settings).status(current_user)


@router.patch("/availability", response_model=OnboardingStatus)
async def update_availability(
    body: AvailabilityUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OnboardingStatus:
    return await _service(db, settings).update_availability(current_user, body)

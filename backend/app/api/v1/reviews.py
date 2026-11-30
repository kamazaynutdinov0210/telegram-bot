"""Weekly review API."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.review import ReviewPreview, ReviewResponse, ReviewSaveRequest
from app.services.review_service import ReviewService

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/preview", response_model=ReviewPreview)
async def preview_review(
    week: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewPreview:
    from datetime import UTC, datetime

    return await ReviewService(db).preview(current_user, week or datetime.now(UTC).date())


@router.post("", response_model=ReviewResponse)
async def save_review(
    body: ReviewSaveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewResponse:
    return await ReviewService(db).save(current_user, body)


@router.get("", response_model=list[ReviewResponse])
async def list_reviews(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ReviewResponse]:
    return await ReviewService(db).list_reviews(current_user)

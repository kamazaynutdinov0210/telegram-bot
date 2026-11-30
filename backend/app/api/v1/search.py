"""Global search API."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.calendar_item import ItemPriority, ItemStatus
from app.models.user import User
from app.schemas.search import SearchResponse
from app.services.search_service import SearchService

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=SearchResponse)
async def global_search(
    q: str = Query(..., min_length=2, max_length=120),
    entity: str = Query(default="all", pattern="^(all|item|attachment)$"),
    status: ItemStatus | None = Query(default=None),
    priority: ItemPriority | None = Query(default=None),
    course: str | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchResponse:
    return await SearchService(db).search(
        current_user,
        q,
        entity=entity,
        status_filter=status,
        priority=priority,
        course_name=course,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )

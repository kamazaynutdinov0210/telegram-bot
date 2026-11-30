from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.calendar import DateDetailResponse
from app.services.calendar_service import CalendarService

router = APIRouter(prefix="/dates", tags=["dates"])


@router.get("/{target_date}", response_model=DateDetailResponse)
async def get_date_detail(
    target_date: date,
    tz: str | None = Query(default=None, description="Optional IANA timezone override"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DateDetailResponse:
    """Return full schedule, deadlines, statuses, and grouped attachments for a date."""
    service = CalendarService(db=db, settings=settings)
    return await service.get_date_detail(current_user, target_date, tz_override=tz)

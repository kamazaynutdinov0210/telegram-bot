"""Notification center API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.reminder import ReminderStatus
from app.models.user import User
from app.schemas.notification import NotificationItem, NotificationList
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationList)
async def list_notifications(
    status: ReminderStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationList:
    return await NotificationService(db).list_notifications(
        current_user, status_filter=status, limit=limit, offset=offset
    )


@router.post("/{reminder_id}/cancel", response_model=NotificationItem)
async def cancel_notification(
    reminder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationItem:
    return await NotificationService(db).cancel(current_user, reminder_id)


@router.post("/{reminder_id}/snooze", response_model=NotificationItem)
async def snooze_notification(
    reminder_id: UUID,
    minutes: int = Query(default=10, ge=1, le=1440),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationItem:
    return await NotificationService(db).snooze(current_user, reminder_id, minutes=minutes)

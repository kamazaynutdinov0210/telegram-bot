"""Onboarding completion and personal availability persistence."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.calendar import CalendarItemCreate
from app.schemas.onboarding import (
    AvailabilityUpdate,
    NotificationPrefs,
    OnboardingCompleteRequest,
    OnboardingStatus,
    PlanningMode,
)
from app.services.calendar_service import CalendarService


class OnboardingService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.users = UserRepository(db)
        self.calendar = CalendarService(db, settings)

    @staticmethod
    def status(user: User) -> OnboardingStatus:
        prefs = user.notification_prefs
        try:
            notifications = (
                NotificationPrefs.model_validate(prefs)
                if isinstance(prefs, dict)
                else NotificationPrefs()
            )
        except Exception:  # noqa: BLE001
            notifications = NotificationPrefs()
        return OnboardingStatus(
            completed=bool(user.onboarding_completed),
            timezone=user.timezone,
            language=user.language,
            planning_mode=PlanningMode(user.planning_mode) if user.planning_mode else None,
            working_hours_start=user.working_hours_start,
            working_hours_end=user.working_hours_end,
            buffer_minutes=user.buffer_minutes,
            notification_prefs=notifications,
            dashboard_config=user.dashboard_config or {},
        )

    async def complete(self, user: User, payload: OnboardingCompleteRequest) -> OnboardingStatus:
        await self.users.update_timezone(user, payload.timezone)
        user.language = payload.language
        user.planning_mode = payload.planning_mode.value
        user.working_hours_start = payload.working_hours_start
        user.working_hours_end = payload.working_hours_end
        user.buffer_minutes = payload.buffer_minutes
        user.notification_prefs = payload.notification_prefs.model_dump()
        user.dashboard_config = payload.dashboard_config
        user.onboarding_completed = True

        if payload.create_sample_data:
            await self._create_samples(user)

        await self.db.commit()
        await self.db.refresh(user)
        return self.status(user)

    async def update_availability(
        self,
        user: User,
        payload: AvailabilityUpdate,
    ) -> OnboardingStatus:
        data = payload.model_dump(exclude_unset=True, exclude_none=True)
        prefs = data.pop("notification_prefs", None)
        if prefs is not None:
            user.notification_prefs = prefs if isinstance(prefs, dict) else prefs.model_dump()
        for field, value in data.items():
            setattr(user, field, value)
        await self.db.commit()
        await self.db.refresh(user)
        return self.status(user)

    async def _create_samples(self, user: User) -> None:
        """Create clearly-labelled starter items (opt-in only)."""
        now = datetime.now(UTC)
        samples = [
            CalendarItemCreate(
                title="Welcome to ChronoMate (sample)",
                description="Edit or delete this sample event. Open the Mini App to explore.",
                item_type="event",
                start_at=now + timedelta(days=1, hours=9),
                end_at=now + timedelta(days=1, hours=10),
            ),
            CalendarItemCreate(
                title="Sample assignment",
                description="A sample deadline you can safely remove.",
                item_type="assignment",
                priority="medium",
                due_at=now + timedelta(days=3),
            ),
            CalendarItemCreate(
                title="Sample study task",
                description="Try starting a focus session on this task.",
                item_type="task",
                due_at=now + timedelta(days=2),
            ),
        ]
        for payload in samples:
            created = await self.calendar.create_item(user, payload)
            item = await self.calendar.repo.get_owned(user.id, created.id)
            if item:
                item.is_sample = True
                await self.db.commit()


__all__ = ["OnboardingService"]

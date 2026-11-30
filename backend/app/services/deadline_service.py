"""Deadline intelligence: on-demand warnings without automatic changes.

Never mutates calendar items or deadlines. Warnings are deterministic per day
and user, so a dismissed warning stays dismissed until the next day window.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus
from app.models.user import User
from app.schemas.deadline import (
    DeadlineAnalysis,
    DeadlineSettings,
    DeadlineSettingsUpdate,
    DeadlineWarning,
)

_SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


class DeadlineService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ------------------------------------------------------------- settings
    @staticmethod
    def get_settings(user: User) -> DeadlineSettings:
        raw = user.deadline_settings
        if not isinstance(raw, dict):
            return DeadlineSettings()
        try:
            return DeadlineSettings.model_validate(raw)
        except Exception:  # noqa: BLE001 - fall back on corrupt preferences
            return DeadlineSettings()

    async def update_settings(
        self,
        user: User,
        payload: DeadlineSettingsUpdate,
    ) -> DeadlineSettings:
        current = self.get_settings(user).model_dump()
        current.update(payload.model_dump(exclude_unset=True, exclude_none=True))
        settings = DeadlineSettings.model_validate(current)
        user.deadline_settings = settings.model_dump(mode="json")
        await self.db.commit()
        return settings

    # -------------------------------------------------------------- analysis
    @staticmethod
    def _tz(user: User) -> ZoneInfo:
        try:
            return ZoneInfo(user.timezone or "UTC")
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    @staticmethod
    def _warning_id(key: str) -> str:
        return str(uuid5(NAMESPACE_URL, key))

    @staticmethod
    def _as_utc(dt: datetime) -> datetime:
        """Normalize naive DB datetimes (SQLite) to aware UTC."""
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    async def analyze(self, user: User, now: datetime | None = None) -> DeadlineAnalysis:
        now = self._as_utc(now or datetime.now(UTC))
        settings = self.get_settings(user)
        tz = self._tz(user)
        analysis = DeadlineAnalysis(generated_at=now, timezone=user.timezone or "UTC")

        if not settings.enabled:
            return analysis

        stmt = (
            select(CalendarItem)
            .where(
                CalendarItem.user_id == user.id,
                CalendarItem.due_at.is_not(None),
                CalendarItem.status.in_([ItemStatus.PENDING, ItemStatus.IN_PROGRESS]),
            )
            .order_by(CalendarItem.due_at.asc())
            .limit(100)
        )
        items = list((await self.db.execute(stmt)).scalars().all())

        dismissed = set(user.dismissed_warnings or [])
        warnings: list[DeadlineWarning] = []
        local_dates: dict[str, list[CalendarItem]] = {}

        for item in items:
            if item.due_at is None:
                continue
            due = self._as_utc(item.due_at)
            local_day = due.astimezone(tz).date().isoformat()
            local_dates.setdefault(local_day, []).append(item)

            hours = (due - now).total_seconds() / 3600
            kind: str | None = None
            severity = "info"
            message = ""
            suggestions: list[str] = []

            if hours < 0:
                kind = "overdue"
                severity = "critical"
                message = f"Overdue by {abs(hours):.0f}h — needs your decision."
                suggestions = [
                    "Mark it complete if already done",
                    "Reschedule to a new date if still needed (approval required)",
                ]
                analysis.overdue += 1
            else:
                threshold = settings.upcoming_hours.get(item.item_type, 24)
                if hours <= threshold:
                    kind = "upcoming"
                    severity = "warning" if hours <= threshold / 2 else "info"
                    message = f"Due in {hours:.0f}h on {due.astimezone(tz):%d %b %H:%M}."
                    suggestions = ["Start now to avoid a last-minute rush"]
                    if not item.checklist:
                        suggestions.append("Split it into steps in the workspace")
                    analysis.upcoming += 1

            if kind is None:
                continue

            key = f"{kind}:{item.id}:{local_day}"
            warning_id = self._warning_id(key)
            if warning_id in dismissed:
                continue

            warnings.append(
                DeadlineWarning(
                    id=warning_id,
                    kind=kind,
                    item_id=item.id,
                    title=item.title,
                    due_at=due,
                    hours_until_due=round(hours, 1),
                    severity=severity,
                    message=message,
                    suggestions=suggestions,
                )
            )

        # Clusters of deadlines on the same local date.
        today = now.astimezone(tz).date().isoformat()
        for day, day_items in local_dates.items():
            if day < today or len(day_items) < settings.cluster_min_items:
                continue
            key = f"cluster:{user.id}:{day}"
            warning_id = self._warning_id(key)
            if warning_id in dismissed:
                continue
            titles = ", ".join(i.title for i in day_items[:3])
            warnings.append(
                DeadlineWarning(
                    id=warning_id,
                    kind="cluster",
                    title=f"{len(day_items)} deadlines on {day}",
                    due_at=self._as_utc(day_items[0].due_at) if day_items[0].due_at else None,
                    severity="warning",
                    message=f"Several deadlines cluster on {day}: {titles}.",
                    suggestions=[
                        "Start the earliest or highest-priority item first",
                        "Reschedule one item only with your explicit approval",
                    ],
                )
            )
            analysis.clusters += 1

        warnings.sort(key=lambda w: (_SEVERITY_ORDER.get(w.severity, 9), w.due_at or now))
        analysis.warnings = warnings
        return analysis

    # ------------------------------------------------------------- dismissal
    async def dismiss(
        self,
        user: User,
        warning_id: str,
        now: datetime | None = None,
    ) -> None:
        analysis = await self.analyze(user, now=now)
        if not any(w.id == warning_id for w in analysis.warnings):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Warning not found or already dismissed.",
            )
        dismissed = list(user.dismissed_warnings or [])
        if warning_id not in dismissed:
            dismissed.append(warning_id)
        user.dismissed_warnings = dismissed[-200:]  # bounded growth
        await self.db.commit()

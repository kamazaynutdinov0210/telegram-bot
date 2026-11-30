"""Focus mode business logic: start / pause / resume / finish / history.

Only timestamps are tracked. No activity monitoring or unrelated user data is
collected. Sessions are always linked to the authenticated user.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import create_file_access_token
from app.models.attachment import Attachment
from app.models.calendar_item import CalendarItem
from app.models.focus_session import FocusSession, FocusStatus
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.focus import (
    AttachmentBrief,
    FocusSessionResponse,
    FocusSettings,
    FocusSettingsUpdate,
)


class FocusService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.items = CalendarItemRepository(db)

    # ------------------------------------------------------------- settings
    @staticmethod
    def get_settings(user: User) -> FocusSettings:
        raw = user.focus_settings
        if not isinstance(raw, dict):
            return FocusSettings()
        try:
            return FocusSettings.model_validate(raw)
        except Exception:  # noqa: BLE001
            return FocusSettings()

    async def update_settings(
        self,
        user: User,
        payload: FocusSettingsUpdate,
    ) -> FocusSettings:
        current = self.get_settings(user).model_dump()
        current.update(payload.model_dump(exclude_unset=True, exclude_none=True))
        settings = FocusSettings.model_validate(current)
        user.focus_settings = settings.model_dump()
        await self.db.commit()
        return settings

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _as_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    @staticmethod
    def _elapsed(session: FocusSession, now: datetime) -> int:
        seconds = session.accumulated_seconds or 0
        if session.status == FocusStatus.ACTIVE:
            since = session.resumed_at or session.started_at
            if since:
                seconds += int((now - FocusService._as_utc(since)).total_seconds())
        return max(0, seconds)

    async def _owned_session(self, user: User, session_id: UUID) -> FocusSession:
        result = await self.db.execute(
            select(FocusSession).where(
                FocusSession.id == session_id,
                FocusSession.user_id == user.id,
            )
        )
        session = result.scalar_one_or_none()
        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Focus session not found.",
            )
        return session

    async def _to_response(
        self,
        session: FocusSession,
        now: datetime | None = None,
    ) -> FocusSessionResponse:
        now = now or datetime.now(UTC)
        elapsed = self._elapsed(session, now)
        item: CalendarItem | None = None
        if session.item_id:
            item = await self.items.get_owned(session.user_id, session.item_id)

        files: list[AttachmentBrief] = []
        if item:
            att_stmt = select(Attachment).where(
                Attachment.item_id == item.id,
                Attachment.is_deleted.is_(False),
            )
            for att in (await self.db.execute(att_stmt)).scalars().all():
                token = create_file_access_token(
                    att.id,
                    session.user_id,
                    self.settings.FILE_TOKEN_SECRET,
                    self.settings.FILE_TOKEN_TTL_SECONDS,
                )
                files.append(
                    AttachmentBrief(
                        id=att.id,
                        display_name=att.display_name,
                        file_extension=att.file_extension,
                        download_url=(
                            f"{self.settings.API_V1_PREFIX}/attachments/{att.id}"
                            f"/download?token={token}"
                        ),
                    )
                )

        return FocusSessionResponse(
            id=session.id,
            user_id=session.user_id,
            item_id=session.item_id,
            item_title=item.title if item else None,
            item_notes=item.notes if item else None,
            files=files,
            status=session.status,
            planned_minutes=session.planned_minutes,
            break_minutes=session.break_minutes,
            started_at=session.started_at,
            paused_at=session.paused_at,
            resumed_at=session.resumed_at,
            ended_at=session.ended_at,
            elapsed_seconds=elapsed,
            remaining_seconds=max(0, session.planned_minutes * 60 - elapsed),
        )

    # -------------------------------------------------------------- actions
    async def start(
        self,
        user: User,
        item_id: UUID | None = None,
        session_minutes: int | None = None,
    ) -> FocusSessionResponse:
        active = await self.get_active(user)
        if active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A focus session is already active.",
            )
        if item_id:
            item = await self.items.get_owned(user.id, item_id)
            if item is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Calendar item not found.",
                )
        prefs = self.get_settings(user)
        now = datetime.now(UTC)
        session = FocusSession(
            user_id=user.id,
            item_id=item_id,
            status=FocusStatus.ACTIVE,
            planned_minutes=session_minutes or prefs.session_minutes,
            break_minutes=prefs.break_minutes,
            started_at=now,
            accumulated_seconds=0,
        )
        self.db.add(session)
        await self.db.commit()
        return await self._to_response(session, now)

    async def get_active(self, user: User) -> FocusSessionResponse | None:
        result = await self.db.execute(
            select(FocusSession).where(
                FocusSession.user_id == user.id,
                FocusSession.status.in_([FocusStatus.ACTIVE, FocusStatus.PAUSED]),
            ).order_by(FocusSession.started_at.desc()).limit(1)
        )
        session = result.scalar_one_or_none()
        return await self._to_response(session) if session else None

    async def pause(self, user: User, session_id: UUID) -> FocusSessionResponse:
        session = await self._owned_session(user, session_id)
        if session.status != FocusStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only an active session can be paused.",
            )
        now = datetime.now(UTC)
        session.accumulated_seconds = self._elapsed(session, now)
        session.paused_at = now
        session.resumed_at = None
        session.status = FocusStatus.PAUSED
        await self.db.commit()
        return await self._to_response(session, now)

    async def resume(self, user: User, session_id: UUID) -> FocusSessionResponse:
        session = await self._owned_session(user, session_id)
        if session.status != FocusStatus.PAUSED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only a paused session can be resumed.",
            )
        now = datetime.now(UTC)
        session.resumed_at = now
        session.paused_at = None
        session.status = FocusStatus.ACTIVE
        await self.db.commit()
        return await self._to_response(session, now)

    async def finish(self, user: User, session_id: UUID) -> FocusSessionResponse:
        session = await self._owned_session(user, session_id)
        if session.status not in (FocusStatus.ACTIVE, FocusStatus.PAUSED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This session is already finished.",
            )
        now = datetime.now(UTC)
        if session.status == FocusStatus.ACTIVE:
            session.accumulated_seconds = self._elapsed(session, now)
        session.ended_at = now
        session.status = FocusStatus.COMPLETED
        await self.db.commit()
        return await self._to_response(session, now)

    async def cancel(self, user: User, session_id: UUID) -> FocusSessionResponse:
        session = await self._owned_session(user, session_id)
        if session.status in (FocusStatus.COMPLETED, FocusStatus.CANCELLED):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This session is already closed.",
            )
        now = datetime.now(UTC)
        if session.status == FocusStatus.ACTIVE:
            session.accumulated_seconds = self._elapsed(session, now)
        session.ended_at = now
        session.status = FocusStatus.CANCELLED
        await self.db.commit()
        return await self._to_response(session, now)

    async def history(self, user: User, limit: int = 20) -> list[FocusSessionResponse]:
        if not self.get_settings(user).record_completed:
            return []
        result = await self.db.execute(
            select(FocusSession)
            .where(
                FocusSession.user_id == user.id,
                FocusSession.status.in_([FocusStatus.COMPLETED, FocusStatus.CANCELLED]),
            )
            .order_by(FocusSession.started_at.desc())
            .limit(limit)
        )
        return [await self._to_response(s) for s in result.scalars().all()]


__all__ = ["FocusService"]

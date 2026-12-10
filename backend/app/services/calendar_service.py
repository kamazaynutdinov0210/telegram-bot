from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import create_file_access_token
from app.models.academic import Course
from app.models.attachment import Attachment, AttachmentPurpose
from app.models.calendar_item import (
    CalendarItem,
    GoogleSyncStatus,
    ItemStatus,
    ItemType,
)
from app.models.project import Project
from app.models.reminder import Reminder, ReminderStatus
from app.models.user import User
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.calendar import (
    AssignmentWorkspaceResponse,
    AttachmentSummary,
    CalendarItemCreate,
    CalendarItemResponse,
    CalendarItemUpdate,
    ChecklistItem,
    DateDetailResponse,
    DateDetailSummary,
    ItemAttachmentGroup,
    ReminderSummary,
    WorkspaceFileGroup,
    WorkspaceProgress,
)
from app.services.storage_service import PrivateFileStorage


class CalendarService:
    """Business logic for calendar items, reminders scheduling, and date detail aggregation."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.repo = CalendarItemRepository(db)

    def _to_attachment_summary(self, att: Attachment, user_id: UUID) -> AttachmentSummary:
        preview_tok = create_file_access_token(
            attachment_id=att.id,
            user_id=user_id,
            secret_key=self.settings.FILE_TOKEN_SECRET,
            ttl_seconds=self.settings.FILE_TOKEN_TTL_SECONDS,
            disposition="inline",
        )
        download_tok = create_file_access_token(
            attachment_id=att.id,
            user_id=user_id,
            secret_key=self.settings.FILE_TOKEN_SECRET,
            ttl_seconds=self.settings.FILE_TOKEN_TTL_SECONDS,
            disposition="attachment",
        )
        prefix = self.settings.API_V1_PREFIX
        return AttachmentSummary(
            id=att.id,
            item_id=att.item_id,
            display_name=att.display_name,
            original_filename=att.original_filename,
            mime_type=att.mime_type,
            file_extension=att.file_extension,
            size_bytes=att.size_bytes,
            created_at=att.created_at,
            purpose=att.purpose,
            preview_url=f"{prefix}/attachments/{att.id}/download?token={preview_tok}&inline=1",
            download_url=f"{prefix}/attachments/{att.id}/download?token={download_tok}",
        )

    def to_item_response(self, item: CalendarItem, user_id: UUID) -> CalendarItemResponse:
        active_attachments = [
            self._to_attachment_summary(att, user_id)
            for att in item.attachments
            if not att.is_deleted
        ]
        active_attachments.sort(key=lambda a: a.created_at)
        return CalendarItemResponse(
            id=item.id,
            user_id=item.user_id,
            title=item.title,
            description=item.description,
            item_type=item.item_type,
            priority=item.priority,
            status=item.status,
            start_at=item.start_at,
            end_at=item.end_at,
            due_at=item.due_at,
            all_day=item.all_day,
            timezone=item.timezone,
            course_name=item.course_name,
            location=item.location,
            release_at=item.release_at,
            submission_link=item.submission_link,
            notes=item.notes,
            checklist=[ChecklistItem.model_validate(step) for step in (item.checklist or [])],
            series_id=item.series_id,
            recurrence_rule=item.recurrence_rule,
            is_exception=item.is_exception,
            is_occurrence=item.is_occurrence,
            is_sample=item.is_sample,
            course_id=item.course_id,
            project_id=item.project_id,
            grade=float(item.grade) if item.grade is not None else None,
            max_grade=float(item.max_grade) if item.max_grade is not None else None,
            grade_weight=float(item.grade_weight) if item.grade_weight is not None else None,
            submitted_at=item.submitted_at,
            completed_at=item.completed_at,
            google_event_id=item.google_event_id,
            google_sync_status=item.google_sync_status,
            created_at=item.created_at,
            updated_at=item.updated_at,
            attachments=active_attachments,
        )

    @staticmethod
    def _to_utc(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    async def _validated_course_id(self, user: User, course_id) -> None:
        if course_id is None:
            return
        found = await self.db.scalar(
            select(Course.id).where(Course.id == course_id, Course.user_id == user.id)
        )
        if found is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Course not found.",
            )

    async def _validated_project_id(self, user: User, project_id) -> None:
        if project_id is None:
            return
        found = await self.db.scalar(
            select(Project.id).where(Project.id == project_id, Project.user_id == user.id)
        )
        if found is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found.",
            )

    async def create_item(self, user: User, payload: CalendarItemCreate) -> CalendarItemResponse:
        await self._validated_course_id(user, payload.course_id)
        await self._validated_project_id(user, payload.project_id)
        tz_name = payload.timezone or user.timezone
        sync_status = (
            GoogleSyncStatus.PENDING_PUSH
            if user.google_calendar_connected
            else GoogleSyncStatus.NOT_LINKED
        )
        item = CalendarItem(
            user_id=user.id,
            title=payload.title.strip(),
            description=payload.description,
            item_type=payload.item_type,
            priority=payload.priority,
            status=ItemStatus.PENDING,
            start_at=self._to_utc(payload.start_at),
            end_at=self._to_utc(payload.end_at),
            due_at=self._to_utc(payload.due_at),
            all_day=payload.all_day,
            timezone=tz_name,
            course_name=payload.course_name,
            location=payload.location,
            release_at=self._to_utc(payload.release_at),
            submission_link=payload.submission_link,
            notes=payload.notes,
            checklist=[step.model_dump() for step in payload.checklist],
            course_id=payload.course_id,
            project_id=payload.project_id,
            google_sync_status=sync_status,
        )
        await self.repo.create(item)

        if payload.remind_at is not None:
            await self._upsert_pending_reminder(user.id, item.id, self._to_utc(payload.remind_at))

        await self.db.commit()
        created = await self.repo.get_owned(user.id, item.id)
        assert created is not None
        return self.to_item_response(created, user.id)

    async def get_owned_item_or_404(self, user: User, item_id: UUID) -> CalendarItem:
        item = await self.repo.get_owned(user.id, item_id)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Calendar item not found.",
            )
        return item

    async def get_item(self, user: User, item_id: UUID) -> CalendarItemResponse:
        item = await self.get_owned_item_or_404(user, item_id)
        return self.to_item_response(item, user.id)

    # ------------------------------------------------- assignment workspace
    async def get_workspace(self, user: User, item_id: UUID) -> AssignmentWorkspaceResponse:
        """Return one item's workspace: metadata, checklist, files by purpose."""
        item = await self.get_owned_item_or_404(user, item_id)
        resp = self.to_item_response(item, user.id)

        groups: list[WorkspaceFileGroup] = []
        for purpose in AttachmentPurpose:
            files = [a for a in resp.attachments if a.purpose == purpose]
            if files:
                groups.append(WorkspaceFileGroup(purpose=purpose, attachments=files))

        total = len(resp.checklist)
        done = sum(1 for step in resp.checklist if step.done)
        percent = round(done / total * 100) if total else 0

        return AssignmentWorkspaceResponse(
            item_id=resp.id,
            title=resp.title,
            item_type=resp.item_type,
            course_name=resp.course_name,
            description=resp.description,
            release_at=resp.release_at,
            due_at=resp.due_at,
            priority=resp.priority,
            status=resp.status,
            notes=resp.notes,
            submission_link=resp.submission_link,
            checklist=resp.checklist,
            progress=WorkspaceProgress(total=total, done=done, percent=percent),
            files_by_purpose=groups,
        )

    async def _mutate_checklist(
        self,
        user: User,
        item_id: UUID,
        mutator,
    ) -> CalendarItemResponse:
        item = await self.get_owned_item_or_404(user, item_id)
        steps = [dict(step) for step in (item.checklist or [])]
        mutator(steps)
        item.checklist = steps
        await self.db.commit()
        updated = await self.repo.get_owned(user.id, item.id)
        assert updated is not None
        return self.to_item_response(updated, user.id)

    async def add_checklist_item(
        self,
        user: User,
        item_id: UUID,
        text: str,
    ) -> CalendarItemResponse:
        step = {"id": uuid4().hex, "text": text.strip()[:255], "done": False}

        def mutator(steps: list[dict]) -> None:
            steps.append(step)

        return await self._mutate_checklist(user, item_id, mutator)

    async def toggle_checklist_item(
        self,
        user: User,
        item_id: UUID,
        step_id: str,
    ) -> CalendarItemResponse:
        def mutator(steps: list[dict]) -> None:
            for step in steps:
                if step.get("id") == step_id:
                    step["done"] = not bool(step.get("done"))
                    return
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Checklist step not found.",
            )

        return await self._mutate_checklist(user, item_id, mutator)

    async def remove_checklist_item(
        self,
        user: User,
        item_id: UUID,
        step_id: str,
    ) -> CalendarItemResponse:
        def mutator(steps: list[dict]) -> None:
            original = len(steps)
            steps[:] = [step for step in steps if step.get("id") != step_id]
            if len(steps) == original:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Checklist step not found.",
                )

        return await self._mutate_checklist(user, item_id, mutator)

    async def list_items(
        self,
        user: User,
        *,
        item_type: ItemType | None = None,
        status_filter: ItemStatus | None = None,
        course_name: str | None = None,
        search: str | None = None,
    ) -> list[CalendarItemResponse]:
        items = await self.repo.list_items(
            user.id,
            item_type=item_type,
            status=status_filter,
            course_name=course_name,
            search=search,
        )
        return [self.to_item_response(item, user.id) for item in items]

    async def update_item(
        self,
        user: User,
        item_id: UUID,
        payload: CalendarItemUpdate,
    ) -> CalendarItemResponse:
        item = await self.get_owned_item_or_404(user, item_id)
        data = payload.model_dump(exclude_unset=True)
        if "course_id" in data:
            await self._validated_course_id(user, data["course_id"])
        if "project_id" in data:
            await self._validated_project_id(user, data["project_id"])
        remind_at = data.pop("remind_at", None)

        old_anchor = self._to_utc(item.start_at or item.due_at)
        for field, value in data.items():
            if field == "title" and isinstance(value, str):
                value = value.strip()
            if field in ("start_at", "end_at", "due_at", "release_at"):
                value = self._to_utc(value)
            setattr(item, field, value)

        if user.google_calendar_connected or item.google_event_id:
            item.google_sync_status = GoogleSyncStatus.PENDING_PUSH

        new_anchor = self._to_utc(item.start_at or item.due_at)
        if item.status in (ItemStatus.COMPLETED, ItemStatus.CANCELLED):
            await self._cancel_pending_reminders(item.id)
        elif remind_at is not None:
            await self._upsert_pending_reminder(user.id, item.id, self._to_utc(remind_at))
        elif old_anchor is not None and new_anchor is not None and old_anchor != new_anchor:
            # Shift existing pending reminders by the same delta when item is rescheduled
            delta = new_anchor - old_anchor
            await self._shift_pending_reminders(item.id, delta)

        await self.db.commit()
        updated = await self.repo.get_owned(user.id, item.id)
        assert updated is not None
        return self.to_item_response(updated, user.id)

    async def complete_item(self, user: User, item_id: UUID) -> CalendarItemResponse:
        return await self.update_item(
            user,
            item_id,
            CalendarItemUpdate(status=ItemStatus.COMPLETED),
        )

    async def delete_item(self, user: User, item_id: UUID) -> None:
        item = await self.get_owned_item_or_404(user, item_id)
        storage_keys = [att.storage_key for att in item.attachments]
        await self.repo.delete(item)
        await self.db.commit()
        storage = PrivateFileStorage(self.settings.storage_root_path)
        for key in storage_keys:
            storage.delete(key)

    async def get_date_detail(
        self,
        user: User,
        target_date: date,
        tz_override: str | None = None,
    ) -> DateDetailResponse:
        tz_name = tz_override or user.timezone
        try:
            tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown IANA timezone: {tz_name}",
            ) from exc

        local_start = datetime.combine(target_date, time(0, 0), tzinfo=tz)
        local_end = local_start + timedelta(days=1)
        day_start_utc = local_start.astimezone(UTC)
        day_end_utc = local_end.astimezone(UTC)

        items = await self.repo.list_for_date_window(user.id, day_start_utc, day_end_utc)
        item_responses = [self.to_item_response(item, user.id) for item in items]

        # Pending reminders belonging to this date's items, in chronological order.
        reminders: list[ReminderSummary] = []
        item_ids = [item.id for item in items]
        if item_ids:
            rem_stmt = (
                select(Reminder)
                .where(
                    Reminder.user_id == user.id,
                    Reminder.item_id.in_(item_ids),
                    Reminder.status == ReminderStatus.PENDING,
                )
                .order_by(Reminder.remind_at.asc())
            )
            reminders = [
                ReminderSummary(
                    id=r.id,
                    item_id=r.item_id,
                    remind_at=r.remind_at,
                    status=r.status,
                    channel=r.channel,
                )
                for r in (await self.db.execute(rem_stmt)).scalars().all()
            ]

        # Group attachments strictly per item so multi-assignment dates remain separated
        attachments_by_item = [
            ItemAttachmentGroup(
                item_id=resp.id,
                item_title=resp.title,
                item_type=resp.item_type,
                attachments=resp.attachments,
            )
            for resp in item_responses
            if resp.attachments
        ]

        summary = DateDetailSummary(
            total=len(item_responses),
            events=sum(1 for i in item_responses if i.item_type == ItemType.EVENT),
            assignments=sum(1 for i in item_responses if i.item_type == ItemType.ASSIGNMENT),
            exams=sum(1 for i in item_responses if i.item_type == ItemType.EXAM),
            tasks=sum(1 for i in item_responses if i.item_type == ItemType.TASK),
            completed=sum(1 for i in item_responses if i.status == ItemStatus.COMPLETED),
            pending=sum(
                1
                for i in item_responses
                if i.status in (ItemStatus.PENDING, ItemStatus.IN_PROGRESS)
            ),
            total_attachments=sum(len(i.attachments) for i in item_responses),
        )

        return DateDetailResponse(
            date=target_date,
            timezone=tz_name,
            items=item_responses,
            attachments_by_item=attachments_by_item,
            reminders=reminders,
            summary=summary,
        )

    async def snooze_reminder(
        self,
        user: User,
        item_id: UUID,
        minutes: int = 10,
    ) -> None:
        """Reschedule the item's pending reminder. Ownership is enforced first."""
        item = await self.get_owned_item_or_404(user, item_id)
        await self._cancel_pending_reminders(item.id)
        await self._upsert_pending_reminder(
            user.id,
            item.id,
            datetime.now(UTC) + timedelta(minutes=minutes),
        )
        await self.db.commit()

    async def cancel_reminders(self, user: User, item_id: UUID) -> None:
        """Cancel an item's pending reminders after an ownership check."""
        item = await self.get_owned_item_or_404(user, item_id)
        await self._cancel_pending_reminders(item.id)
        await self.db.commit()

    async def set_reminder(self, user: User, item_id: UUID, remind_at: datetime) -> None:
        """Set (replace) the item's pending reminder at ``remind_at``.

        Ownership is enforced first; any previous pending reminder is
        cancelled via ``_upsert_pending_reminder``.
        """
        item = await self.get_owned_item_or_404(user, item_id)
        await self._upsert_pending_reminder(user.id, item.id, self._to_utc(remind_at))
        await self.db.commit()

    async def _upsert_pending_reminder(
        self,
        user_id: UUID,
        item_id: UUID,
        remind_at: datetime,
    ) -> None:
        await self._cancel_pending_reminders(item_id)
        reminder = Reminder(
            user_id=user_id,
            item_id=item_id,
            remind_at=remind_at,
            status=ReminderStatus.PENDING,
            max_retries=self.settings.REMINDER_MAX_RETRIES,
            idempotency_key=f"rem-{item_id}-{uuid4().hex}",
        )
        self.db.add(reminder)

    async def _cancel_pending_reminders(self, item_id: UUID) -> None:
        stmt = select(Reminder).where(
            Reminder.item_id == item_id,
            Reminder.status == ReminderStatus.PENDING,
        )
        res = await self.db.execute(stmt)
        for rem in res.scalars().all():
            rem.status = ReminderStatus.CANCELLED

    async def _shift_pending_reminders(self, item_id: UUID, delta: timedelta) -> None:
        stmt = select(Reminder).where(
            Reminder.item_id == item_id,
            Reminder.status == ReminderStatus.PENDING,
        )
        res = await self.db.execute(stmt)
        for rem in res.scalars().all():
            rem_utc = self._to_utc(rem.remind_at)
            assert rem_utc is not None
            rem.remind_at = rem_utc + delta
            rem.idempotency_key = f"rem-{item_id}-{uuid4().hex}"

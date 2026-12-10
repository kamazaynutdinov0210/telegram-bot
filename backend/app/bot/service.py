"""Business logic for the Telegram bot, bridging aiogram handlers and domain services."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import ItemStatus
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.focus import FocusSettings
from app.schemas.notification import NotificationList
from app.schemas.onboarding import OnboardingStatus
from app.services.attachment_service import AttachmentService
from app.services.calendar_service import CalendarService
from app.services.folder_service import FolderService
from app.services.nlp_parser import parse_natural_language
from app.services.note_service import NoteService
from app.services.notification_service import NotificationService
from app.services.project_service import ProjectService


class BotService:
    """Application logic for Telegram bot flows.

    Each method receives an open async DB session so the bot layer stays
    independent of request lifecycle management.
    """

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.calendar = CalendarService(db, settings)
        self.attachments = AttachmentService(db, settings)
        self.users = UserRepository(db)
        self.notes = NoteService(db)
        self.folders = FolderService(db)
        self.projects = ProjectService(db)
        self.notifications = NotificationService(db)

    # ------------------------------------------------------------------ user
    async def get_or_create_user(
        self,
        telegram_id: int,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> User:
        return await self.users.upsert_from_telegram(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )

    async def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        return await self.users.get_by_telegram_id(telegram_id)

    # ---------------------------------------------------------------- items
    async def create_item_from_nlp(
        self,
        user: User,
        text: str,
    ) -> tuple[Any, float]:
        """Parse natural language and persist the resulting calendar item.

        Returns ``(item_response, confidence)``.
        """
        tz_name = user.timezone or "UTC"
        parsed = parse_natural_language(text, tz_name=tz_name)
        item = await self.calendar.create_item(user, parsed.item)
        return item, parsed.confidence

    async def list_upcoming_items(self, user: User, limit: int = 10) -> list[Any]:
        now_utc = datetime.now(UTC)
        items = await self.calendar.repo.list_items(
            user.id,
            from_dt=now_utc,
            to_dt=now_utc + timedelta(days=30),
            limit=limit,
        )
        return [self.calendar.to_item_response(item, user.id) for item in items]

    async def get_date_detail_text(
        self,
        user: User,
        target_date,
        tz_override: str | None = None,
    ) -> tuple[str, Any]:
        """Return formatted date-detail text and inline keyboard."""
        from app.bot.formatting import date_header_text, empty_date_text, item_card_text

        detail = await self.calendar.get_date_detail(user, target_date, tz_override=tz_override)
        header = (
            date_header_text(detail.date.isoformat(), detail.timezone, detail.summary.total)
            if detail.summary.total
            else empty_date_text(detail.date.isoformat(), detail.timezone)
        )

        blocks = [header]
        for item in detail.items:
            blocks.append(
                item_card_text(
                    title=item.title,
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
                    description=item.description,
                    attachment_count=len(item.attachments),
                )
            )
        text = "\n".join(blocks)

        # Simple keyboard: back to menu + today
        from app.bot.keyboards import date_navigation_keyboard

        keyboard = date_navigation_keyboard(detail.date.isoformat())
        return text, keyboard

    async def create_from_capture(
        self,
        user: User,
        draft,
        *,
        file_bytes: bytes | None = None,
        filename: str | None = None,
        telegram_file_id: str | None = None,
        telegram_file_unique_id: str | None = None,
    ):
        """Create a confirmed capture draft as a real item, optionally with its file.

        Reuses CalendarService and AttachmentService; no item is created until
        this method is called after explicit user confirmation.
        """
        item = await self.calendar.create_item(user, draft.to_item_create())
        attachment_error: str | None = None
        if file_bytes is not None and filename:
            try:
                await self.attachments.upload_for_item(
                    user,
                    UUID(str(item.id)),
                    filename=filename,
                    content=file_bytes,
                    display_name=filename,
                    telegram_file_id=telegram_file_id,
                    telegram_file_unique_id=telegram_file_unique_id,
                )
            except Exception as exc:  # noqa: BLE001 - item already created
                attachment_error = str(exc)[:200]
        return item, attachment_error

    async def get_workspace_summary(self, user: User, item_id: UUID) -> str:
        from app.bot.formatting import workspace_card_text

        workspace = await self.calendar.get_workspace(user, item_id)
        return workspace_card_text(workspace)

    async def get_owned_item_or_none(self, user: User, item_id: UUID):
        return await self.calendar.repo.get_owned(user.id, item_id)

    async def complete_item(self, user: User, item_id: UUID):
        return await self.calendar.complete_item(user, item_id)

    async def focus_active(self, user: User):
        from app.services.focus_service import FocusService

        return await FocusService(self.db, self.settings).get_active(user)

    async def focus_history(self, user: User, limit: int = 20):
        from app.services.focus_service import FocusService

        return await FocusService(self.db, self.settings).history(user, limit=limit)

    async def focus_start(self, user: User, item_id: UUID | None = None):
        from app.services.focus_service import FocusService

        return await FocusService(self.db, self.settings).start(user, item_id=item_id)

    async def focus_action(self, user: User, session_id: UUID, action: str):
        from app.services.focus_service import FocusService

        service = FocusService(self.db, self.settings)
        return await getattr(service, action)(user, session_id)

    async def insights_summary(self, user: User):
        from app.services.insights_service import InsightsService

        return await InsightsService(self.db).summary(user)

    async def weekly_review_preview(self, user: User):
        from datetime import UTC, datetime

        from app.services.review_service import ReviewService

        return await ReviewService(self.db).preview(user, datetime.now(UTC).date())

    async def list_habits(self, user: User):
        from app.services.habit_service import HabitService

        return await HabitService(self.db).list_habits(user)

    async def check_in_habit(self, user: User, habit_id: UUID):
        from datetime import date

        from app.schemas.habits import HabitLogRequest
        from app.services.habit_service import HabitService

        return await HabitService(self.db).log(
            user,
            habit_id,
            HabitLogRequest(log_date=date.today(), count=1),
        )

    async def list_courses(self, user: User):
        from app.services.academic_service import AcademicService

        return await AcademicService(self.db).list_courses(user)

    async def list_recurring(self, user: User) -> list[Any]:
        """Return the user's recurring calendar items (real rows only)."""
        items = await self.calendar.repo.list_items(user.id, limit=50)
        return [
            item
            for item in items
            if getattr(item, "recurrence_rule", None) or getattr(item, "recurrence_id", None)
        ]

    async def list_notes(self, user: User) -> list[Any]:
        return await self.notes.list_notes(user)

    async def list_folders(self, user: User) -> list[Any]:
        return await self.folders.list_folders(user)

    def focus_settings(self, user: User) -> FocusSettings:
        from app.services.focus_service import FocusService

        return FocusService(self.db, self.settings).get_settings(user)

    def onboarding_status(self, user: User) -> OnboardingStatus:
        from app.services.onboarding_service import OnboardingService

        return OnboardingService(self.db, self.settings).status(user)

    async def list_notifications(self, user: User) -> NotificationList:
        return await self.notifications.list_notifications(user)

    async def plan_today(self, user: User):
        from datetime import UTC, date, datetime, timedelta

        from app.schemas.planner import SuggestionRequest
        from app.services.scheduling_engine import SchedulingEngine

        now = datetime.now(UTC)
        items = await self.calendar.repo.list_items(
            user.id,
            status=ItemStatus.PENDING,
            from_dt=now - timedelta(days=1),
            to_dt=now + timedelta(days=7),
            limit=5,
        )
        task_ids = [item.id for item in items]
        durations = {item.id: 30 for item in items}
        return await SchedulingEngine(self.db, self.settings).suggest(
            user,
            SuggestionRequest(plan_date=date.today(), task_ids=task_ids, durations=durations),
        )

    async def create_backup(self, user: User):
        from app.services.backup_service import BackupService

        return await BackupService(self.db, self.settings).create_backup(user)

    async def get_owned_backup(self, user: User, backup_id):
        from app.services.backup_service import BackupService

        return await BackupService(self.db, self.settings).get_owned_backup(user, backup_id)

    async def search(self, user: User, query: str):
        from app.services.search_service import SearchService

        return await SearchService(self.db).search(user, query)

    async def get_deadline_analysis(self, user: User):
        from app.services.deadline_service import DeadlineService

        return await DeadlineService(self.db).analyze(user)

    async def dismiss_deadline_warning(self, user: User, warning_id: str) -> None:
        from app.services.deadline_service import DeadlineService

        await DeadlineService(self.db).dismiss(user, warning_id)

    async def snooze_reminder(self, user: User, item_id: UUID, minutes: int = 10) -> None:
        await self.calendar.snooze_reminder(user, item_id, minutes=minutes)

    async def cancel_reminders(self, user: User, item_id: UUID) -> None:
        await self.calendar.cancel_reminders(user, item_id)

    async def set_reminder(self, user: User, item_id: UUID, remind_at: datetime) -> None:
        await self.calendar.set_reminder(user, item_id, remind_at)

    async def update_item(
        self,
        user: User,
        item_id: UUID,
        **fields: Any,
    ):
        from app.schemas.calendar import CalendarItemUpdate

        return await self.calendar.update_item(user, item_id, CalendarItemUpdate(**fields))

    # -------------------------------------------------------------- files
    async def attach_telegram_file_to_item(
        self,
        user: User,
        item_id: UUID,
        *,
        filename: str,
        content: bytes,
        display_name: str | None = None,
        telegram_file_id: str | None = None,
        telegram_file_unique_id: str | None = None,
    ):
        return await self.attachments.upload_for_item(
            user,
            item_id,
            filename=filename,
            content=content,
            display_name=display_name,
            telegram_file_id=telegram_file_id,
            telegram_file_unique_id=telegram_file_unique_id,
        )

    async def list_attachments_for_item(self, user: User, item_id: UUID):
        return await self.attachments.list_for_item(user, item_id)

    # ------------------------------------------------------------- session
    async def run_in_session(self, func):
        """Convenience for handlers: this service already owns ``self.db``."""
        return func


def bot_service_from_session(db: AsyncSession, settings: Settings) -> BotService:
    return BotService(db=db, settings=settings)


__all__ = ["BotService", "bot_service_from_session"]

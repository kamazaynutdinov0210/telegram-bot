from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import JSON, BigInteger, Boolean, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.academic import Course, Semester
    from app.models.attachment import Attachment
    from app.models.backup import Backup
    from app.models.calendar_item import CalendarItem
    from app.models.collaboration import Workspace, WorkspaceMember
    from app.models.exam_prep import ExamPlan
    from app.models.focus_session import FocusSession
    from app.models.folder import Folder
    from app.models.habit import Habit, Routine
    from app.models.note import Note
    from app.models.planner import DailyPlan, TimeBlock
    from app.models.project import Project
    from app.models.reminder import Reminder
    from app.models.review import WeeklyReview


class User(Base, TimestampMixin):
    """Telegram user profile and encrypted external calendar credentials."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)

    google_calendar_connected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    google_calendar_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    encrypted_google_tokens: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Deadline intelligence: per-user thresholds + dismissed warning IDs
    deadline_settings: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    dismissed_warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    focus_settings: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ui_preferences: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Onboarding & availability
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    planning_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    working_hours_start: Mapped[str] = mapped_column(String(5), default="09:00", nullable=False)
    working_hours_end: Mapped[str] = mapped_column(String(5), default="18:00", nullable=False)
    buffer_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    notification_prefs: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    dashboard_config: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    search_history: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    dismissed_suggestions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    # Optional per-user storage quota override; NULL means use STORAGE_QUOTA_MB.
    storage_quota_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    focus_sessions: Mapped[list[FocusSession]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    backups: Mapped[list[Backup]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    daily_plans: Mapped[list[DailyPlan]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    time_blocks: Mapped[list[TimeBlock]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    semesters: Mapped[list[Semester]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    courses: Mapped[list[Course]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    exam_plans: Mapped[list[ExamPlan]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    habits: Mapped[list[Habit]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    routines: Mapped[list[Routine]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    projects: Mapped[list[Project]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    weekly_reviews: Mapped[list[WeeklyReview]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    notes: Mapped[list[Note]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    workspaces: Mapped[list[Workspace]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )
    workspace_memberships: Mapped[list[WorkspaceMember]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    items: Mapped[list[CalendarItem]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    attachments: Mapped[list[Attachment]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    folders: Mapped[list[Folder]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    reminders: Mapped[list[Reminder]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

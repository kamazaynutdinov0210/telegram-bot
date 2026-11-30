from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.academic import Course
    from app.models.attachment import Attachment
    from app.models.exam_prep import ExamPlan
    from app.models.focus_session import FocusSession
    from app.models.planner import TimeBlock
    from app.models.project import Project
    from app.models.reminder import Reminder
    from app.models.user import User


class ItemType(enum.StrEnum):
    EVENT = "event"
    ASSIGNMENT = "assignment"
    EXAM = "exam"
    TASK = "task"


class ItemPriority(enum.StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class ItemStatus(enum.StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class GoogleSyncStatus(enum.StrEnum):
    NOT_LINKED = "not_linked"
    SYNCED = "synced"
    PENDING_PUSH = "pending_push"
    ERROR = "error"


class CalendarItem(Base, TimestampMixin):
    """Unified model for events, assignments, exams, and personal tasks."""

    __tablename__ = "calendar_items"
    __table_args__ = (
        Index("ix_calendar_items_user_start", "user_id", "start_at"),
        Index("ix_calendar_items_user_due", "user_id", "due_at"),
        Index("ix_calendar_items_user_title", "user_id", "title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    item_type: Mapped[ItemType] = mapped_column(
        Enum(ItemType, native_enum=False),
        default=ItemType.EVENT,
        nullable=False,
    )
    priority: Mapped[ItemPriority] = mapped_column(
        Enum(ItemPriority, native_enum=False),
        default=ItemPriority.MEDIUM,
        nullable=False,
    )
    status: Mapped[ItemStatus] = mapped_column(
        Enum(ItemStatus, native_enum=False),
        default=ItemStatus.PENDING,
        nullable=False,
    )

    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)

    course_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Assignment workspace metadata (additive; safe for existing rows)
    release_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_link: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    checklist: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True, default=list)

    # Recurrence: materialized occurrences share series_id; master holds the rule.
    series_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    recurrence_rule: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_exception: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_occurrence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Academic links and grading
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    grade: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    max_grade: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    grade_weight: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    exam_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exam_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    google_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    google_sync_status: Mapped[GoogleSyncStatus] = mapped_column(
        Enum(GoogleSyncStatus, native_enum=False),
        default=GoogleSyncStatus.NOT_LINKED,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="items")
    attachments: Mapped[list[Attachment]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )
    reminders: Mapped[list[Reminder]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )
    focus_sessions: Mapped[list[FocusSession]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )
    time_blocks: Mapped[list[TimeBlock]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )
    course: Mapped[Course | None] = relationship(back_populates="items")
    project: Mapped[Project | None] = relationship(back_populates="items")
    exam_plan: Mapped[ExamPlan | None] = relationship(
        "ExamPlan",
        back_populates="exam",
        foreign_keys="[ExamPlan.exam_item_id]",
    )
    exam_plan_rel: Mapped[ExamPlan | None] = relationship(
        "ExamPlan",
        back_populates="tasks",
        foreign_keys="[CalendarItem.exam_plan_id]",
    )

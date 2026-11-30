"""Exam preparation plan model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.calendar_item import CalendarItem
    from app.models.user import User
else:
    CalendarItem = "CalendarItem"


class ExamPlan(Base, TimestampMixin):
    __tablename__ = "exam_plans"
    __table_args__ = (Index("ix_exam_plans_user_exam", "user_id", "exam_item_id", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    exam_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calendar_items.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="exam_plans")
    exam: Mapped[CalendarItem] = relationship(
        "CalendarItem",
        back_populates="exam_plan",
        foreign_keys="[ExamPlan.exam_item_id]",
    )
    tasks: Mapped[list[CalendarItem]] = relationship(
        "CalendarItem",
        back_populates="exam_plan_rel",
        foreign_keys="[CalendarItem.exam_plan_id]",
    )

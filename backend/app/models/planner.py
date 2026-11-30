"""Daily plan and time block models."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.calendar_item import CalendarItem
    from app.models.user import User


class BlockSource(enum.StrEnum):
    MANUAL = "manual"
    SUGGESTED = "suggested"


class DailyPlan(Base, TimestampMixin):
    __tablename__ = "daily_plans"
    __table_args__ = (Index("ix_daily_plans_user_date", "user_id", "plan_date", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    plan_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="daily_plans")
    blocks: Mapped[list[TimeBlock]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )


class TimeBlock(Base, TimestampMixin):
    __tablename__ = "time_blocks"
    __table_args__ = (Index("ix_time_blocks_user_start", "user_id", "start_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("daily_plans.id", ondelete="CASCADE"), nullable=True
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("calendar_items.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[BlockSource] = mapped_column(
        String(16), default=BlockSource.MANUAL, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="time_blocks")
    plan: Mapped[DailyPlan | None] = relationship(back_populates="blocks")
    item: Mapped[CalendarItem | None] = relationship(back_populates="time_blocks")

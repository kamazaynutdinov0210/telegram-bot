"""Ownership-scoped habit and routine data access."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.habit import Habit, HabitLog, Routine


class HabitRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_habits(self, user_id: UUID, status=None) -> list[Habit]:
        stmt = select(Habit).where(Habit.user_id == user_id)
        if status:
            stmt = stmt.where(Habit.status == status)
        return list((await self.db.execute(stmt.order_by(Habit.name.asc()))).scalars().all())

    async def get_habit(self, user_id: UUID, habit_id: UUID) -> Habit | None:
        return (
            await self.db.execute(
                select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
            )
        ).scalar_one_or_none()

    async def logs(
        self,
        user_id: UUID,
        habit_id: UUID,
        *,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> list[HabitLog]:
        stmt = select(HabitLog).where(
            HabitLog.user_id == user_id, HabitLog.habit_id == habit_id
        )
        if from_date:
            stmt = stmt.where(HabitLog.log_date >= from_date)
        if to_date:
            stmt = stmt.where(HabitLog.log_date <= to_date)
        return list((await self.db.execute(stmt.order_by(HabitLog.log_date.asc()))).scalars().all())

    async def get_log(self, user_id: UUID, habit_id: UUID, log_date: date) -> HabitLog | None:
        return (
            await self.db.execute(
                select(HabitLog).where(
                    HabitLog.user_id == user_id,
                    HabitLog.habit_id == habit_id,
                    HabitLog.log_date == log_date,
                )
            )
        ).scalar_one_or_none()

    async def list_routines(self, user_id: UUID) -> list[Routine]:
        return list(
            (
                await self.db.execute(
                    select(Routine).where(Routine.user_id == user_id).order_by(Routine.name.asc())
                )
            ).scalars().all()
        )

    async def get_routine(self, user_id: UUID, routine_id: UUID) -> Routine | None:
        return (
            await self.db.execute(
                select(Routine).where(Routine.id == routine_id, Routine.user_id == user_id)
            )
        ).scalar_one_or_none()

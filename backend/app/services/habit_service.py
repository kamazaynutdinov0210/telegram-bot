"""Habit tracking, non-judgemental statistics, and routines."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.habit import Habit, HabitFrequency, HabitLog, Routine
from app.models.user import User
from app.repositories.habit_repo import HabitRepository
from app.schemas.habits import (
    HabitCreate,
    HabitHeatmapDay,
    HabitLogRequest,
    HabitResponse,
    HabitStats,
    HabitUpdate,
    RoutineCreate,
    RoutineResponse,
    RoutineUpdate,
)


class HabitService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = HabitRepository(db)

    @staticmethod
    def _today(user: User) -> date:
        try:
            tz = ZoneInfo(user.timezone or "UTC")
        except ZoneInfoNotFoundError:
            tz = ZoneInfo("UTC")
        return datetime.now(UTC).astimezone(tz).date()

    def _response(self, habit: Habit, today: date, logs: list[HabitLog]) -> HabitResponse:
        today_log = next((log for log in logs if log.log_date == today), None)
        return HabitResponse(
            id=habit.id,
            user_id=habit.user_id,
            name=habit.name,
            category=habit.category,
            frequency_type=habit.frequency_type,
            interval_days=habit.interval_days,
            target_count=habit.target_count,
            reminder_times=habit.reminder_times or [],
            color=habit.color,
            status=habit.status,
            vacation_mode=habit.vacation_mode,
            notes=habit.notes,
            today_count=today_log.count if today_log else 0,
            streak=self._streak(habit, logs, today),
        )

    @staticmethod
    def _is_done(log: HabitLog | None, habit: Habit) -> bool:
        return bool(log and not log.skipped and log.count >= habit.target_count)

    def _streak(self, habit: Habit, logs: list[HabitLog], today: date) -> int:
        by_date = {log.log_date: log for log in logs}
        days_per_step = 1 if habit.frequency_type == HabitFrequency.DAILY else habit.interval_days
        step = timedelta(days=days_per_step)
        cursor = today
        if not self._is_done(by_date.get(cursor), habit):
            cursor -= step
        streak = 0
        while self._is_done(by_date.get(cursor), habit):
            streak += 1
            cursor -= step
        return streak

    async def list_habits(self, user: User) -> list[HabitResponse]:
        today = self._today(user)
        habits = await self.repo.list_habits(user.id)
        result = []
        for habit in habits:
            logs = await self.repo.logs(user.id, habit.id, from_date=today - timedelta(days=400))
            result.append(self._response(habit, today, logs))
        return result

    async def create_habit(self, user: User, payload: HabitCreate) -> HabitResponse:
        habit = Habit(user_id=user.id, **payload.model_dump())
        self.db.add(habit)
        await self.db.commit()
        return self._response(habit, self._today(user), [])

    async def update_habit(
        self,
        user: User,
        habit_id: UUID,
        payload: HabitUpdate,
    ) -> HabitResponse:
        habit = await self.repo.get_habit(user.id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(habit, key, value)
        await self.db.commit()
        today = self._today(user)
        logs = await self.repo.logs(user.id, habit.id, from_date=today - timedelta(days=400))
        return self._response(habit, today, logs)

    async def delete_habit(self, user: User, habit_id: UUID) -> None:
        habit = await self.repo.get_habit(user.id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        await self.db.delete(habit)
        await self.db.commit()

    async def log(self, user: User, habit_id: UUID, payload: HabitLogRequest) -> HabitResponse:
        habit = await self.repo.get_habit(user.id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        log = await self.repo.get_log(user.id, habit_id, payload.log_date)
        if log is None:
            log = HabitLog(
                user_id=user.id,
                habit_id=habit.id,
                log_date=payload.log_date,
                count=payload.count,
                skipped=payload.skipped,
                note=payload.note,
            )
            self.db.add(log)
        else:
            log.count = payload.count
            log.skipped = payload.skipped
            log.note = payload.note
        await self.db.commit()
        today = self._today(user)
        logs = await self.repo.logs(user.id, habit.id, from_date=today - timedelta(days=400))
        return self._response(habit, today, logs)

    async def stats(self, user: User, habit_id: UUID) -> HabitStats:
        habit = await self.repo.get_habit(user.id, habit_id)
        if not habit:
            raise HTTPException(status_code=404, detail="Habit not found.")
        today = self._today(user)
        start = today - timedelta(days=29)
        logs = await self.repo.logs(user.id, habit_id, from_date=start, to_date=today)
        by_date = {log.log_date: log for log in logs}
        days = [start + timedelta(days=i) for i in range(30)]

        heatmap: list[HabitHeatmapDay] = []
        completed_30 = 0
        completed_7 = 0
        skipped_days = 0
        missed = 0
        for day in days:
            log = by_date.get(day)
            done = self._is_done(log, habit)
            if done:
                completed_30 += 1
                if day >= today - timedelta(days=6):
                    completed_7 += 1
            elif log and log.skipped:
                skipped_days += 1
            elif day <= today and not habit.vacation_mode:
                missed += 1
            heatmap.append(
                HabitHeatmapDay(
                    date=day.isoformat(),
                    count=log.count if log else 0,
                    skipped=bool(log and log.skipped),
                )
            )

        all_logs = await self.repo.logs(user.id, habit_id, from_date=today - timedelta(days=400))
        streak = self._streak(habit, all_logs, today)
        longest = streak
        current = 0
        for day in days:
            if self._is_done(by_date.get(day), habit):
                current += 1
                longest = max(longest, current)
            else:
                current = 0

        return HabitStats(
            habit_id=habit.id,
            completion_rate_30d=round(completed_30 / 30 * 100, 1),
            weekly_progress=round(completed_7 / 7 * 100, 1),
            monthly_progress=round(completed_30 / 30 * 100, 1),
            current_streak=streak,
            longest_streak=longest,
            missed_days=missed,
            skipped_days=skipped_days,
            heatmap=heatmap,
        )

    # ------------------------------------------------------------- routines
    async def list_routines(self, user: User) -> list[RoutineResponse]:
        return [RoutineResponse.model_validate(r) for r in await self.repo.list_routines(user.id)]

    async def create_routine(self, user: User, payload: RoutineCreate) -> RoutineResponse:
        routine = Routine(
            user_id=user.id,
            name=payload.name,
            description=payload.description,
            steps=[step.model_dump() for step in payload.steps],
        )
        self.db.add(routine)
        await self.db.commit()
        return RoutineResponse.model_validate(routine)

    async def update_routine(
        self,
        user: User,
        routine_id: UUID,
        payload: RoutineUpdate,
    ) -> RoutineResponse:
        routine = await self.repo.get_routine(user.id, routine_id)
        if not routine:
            raise HTTPException(status_code=404, detail="Routine not found.")
        data = payload.model_dump(exclude_unset=True)
        if "steps" in data and data["steps"] is not None:
            data["steps"] = [step.model_dump() for step in data["steps"]]
        for key, value in data.items():
            setattr(routine, key, value)
        await self.db.commit()
        return RoutineResponse.model_validate(routine)

    async def delete_routine(self, user: User, routine_id: UUID) -> None:
        routine = await self.repo.get_routine(user.id, routine_id)
        if not routine:
            raise HTTPException(status_code=404, detail="Routine not found.")
        await self.db.delete(routine)
        await self.db.commit()


__all__ = ["HabitService"]

"""Rule-based deadline risk, contextual suggestions and descriptive insights.

No AI dependency; every score and suggestion is explainable from user data.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem, ItemStatus, ItemType
from app.models.exam_prep import ExamPlan
from app.models.focus_session import FocusSession
from app.models.habit import HabitLog
from app.models.planner import TimeBlock
from app.models.review import WeeklyReview
from app.models.user import User
from app.schemas.insights import DeadlineRisk, Suggestion, SuggestionList, Summary


class InsightsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    def _working_hours(self, user: User) -> float:
        try:
            sh, sm = (int(p) for p in user.working_hours_start.split(":"))
            eh, em = (int(p) for p in user.working_hours_end.split(":"))
        except (ValueError, AttributeError):
            sh, sm, eh, em = 9, 0, 18, 0
        return max(0.0, ((eh * 60 + em) - (sh * 60 + sm)) / 60)

    async def deadline_risks(self, user: User) -> list[DeadlineRisk]:
        now = datetime.now(UTC)
        rows = list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user.id,
                        CalendarItem.due_at.is_not(None),
                        CalendarItem.status.in_([ItemStatus.PENDING, ItemStatus.IN_PROGRESS]),
                    ).limit(100)
                )
            ).scalars().all()
        )
        booked = await self.db.scalar(
            select(func.count(TimeBlock.id)).where(TimeBlock.user_id == user.id)
        )
        booked_hours = int(booked or 0) * 0.5

        risks: list[DeadlineRisk] = []
        for item in rows:
            due = self._as_utc(item.due_at)
            if due is None:
                continue
            hours_remaining = max(0.0, (due - now).total_seconds() / 3600)
            steps = len(item.checklist or [])
            estimated = round(max(0.5, steps * 0.5) if steps else 1.0, 1)
            remaining_days = max(1, int(hours_remaining // 24))
            available = round(
                max(0.0, self._working_hours(user) * remaining_days - booked_hours), 1
            )
            pressure = (estimated / available * 100) if available > 0 else 100
            urgency = min(40, 240 / max(2, hours_remaining))
            score = int(min(100, max(0, pressure * 0.7 + urgency)))
            level = (
                "critical" if score >= 85 else "high" if score >= 65
                else "medium" if score >= 35 else "low"
            )
            risks.append(
                DeadlineRisk(
                    item_id=item.id,
                    title=item.title,
                    due_at=due,
                    hours_remaining=round(hours_remaining, 1),
                    estimated_hours=estimated,
                    available_hours=available,
                    risk_score=score,
                    level=level,
                    explanation=(
                        f"~{estimated}h work estimated, ~{available}h available before "
                        f"the deadline in {hours_remaining:.0f}h."
                    ),
                )
            )
        risks.sort(key=lambda r: r.risk_score, reverse=True)
        return risks

    async def suggestions(self, user: User) -> SuggestionList:
        now = datetime.now(UTC)
        suggestions: list[Suggestion] = []
        dismissed = set(user.dismissed_suggestions or [])

        def add(key: str, kind: str, title: str, message: str,
                item_id=None, action: str | None = None) -> None:
            if key not in dismissed:
                suggestions.append(
                    Suggestion(
                        key=key,
                        kind=kind,
                        title=title,
                        message=message,
                        item_id=item_id,
                        action=action,
                    )
                )

        risks = await self.deadline_risks(user)
        for risk in risks[:3]:
            if risk.level in ("high", "critical"):
                key = str(uuid5(NAMESPACE_URL, f"risk:{risk.item_id}:{now.date()}"))
                add(
                    key, "deadline", f"Start: {risk.title}",
                    f"{risk.explanation} Consider a focus block today.",
                    item_id=risk.item_id,
                )

        exams = list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user.id,
                        CalendarItem.item_type == ItemType.EXAM,
                        CalendarItem.status != ItemStatus.COMPLETED,
                        CalendarItem.due_at.is_not(None),
                        CalendarItem.due_at <= now + timedelta(days=21),
                    )
                )
            ).scalars().all()
        )
        for exam in exams[:3]:
            has_plan = await self.db.scalar(
                select(ExamPlan.id).where(
                    ExamPlan.user_id == user.id, ExamPlan.exam_item_id == exam.id
                )
            )
            if not has_plan:
                key = str(uuid5(NAMESPACE_URL, f"exam-prep:{exam.id}:{now.date()}"))
                add(
                    key, "preparation", f"Prepare for {exam.title}",
                    "No study plan yet. Generate one from the exam card.",
                    item_id=exam.id,
                )

        assignments = list(
            (
                await self.db.execute(
                    select(CalendarItem).where(
                        CalendarItem.user_id == user.id,
                        CalendarItem.item_type.in_([ItemType.ASSIGNMENT, ItemType.TASK]),
                        CalendarItem.status == ItemStatus.PENDING,
                        CalendarItem.due_at.is_not(None),
                        CalendarItem.due_at <= now + timedelta(days=5),
                    ).limit(20)
                )
            ).scalars().all()
        )
        for item in assignments[:3]:
            if not item.checklist:
                key = str(uuid5(NAMESPACE_URL, f"split:{item.id}:{now.date()}"))
                add(
                    key, "planning", f"Split {item.title}",
                    "This item has no steps. Adding a checklist makes progress visible.",
                    item_id=item.id,
                )

        recent_focus = await self.db.scalar(
            select(func.count(FocusSession.id)).where(
                FocusSession.user_id == user.id,
                FocusSession.status == "completed",
                FocusSession.ended_at >= now - timedelta(hours=2),
            )
        )
        if recent_focus:
            key = str(uuid5(NAMESPACE_URL, f"break:{now.date()}"))
            add(key, "wellbeing", "Take a short break", "You completed a focus session recently.")

        review_this_week = await self.db.scalar(
            select(func.count(WeeklyReview.id)).where(
                WeeklyReview.user_id == user.id,
                WeeklyReview.week_start >= (now - timedelta(days=now.weekday())).date(),
            )
        )
        if not review_this_week:
            key = str(uuid5(NAMESPACE_URL, f"review:{now.date()}"))
            add(
                key, "review", "Do a weekly review",
                "Look back at this week and set next priorities.",
            )

        return SuggestionList(suggestions=suggestions[:8])

    async def dismiss(self, user: User, key: str) -> None:
        current = list(user.dismissed_suggestions or [])
        if key not in current:
            current.append(key)
        user.dismissed_suggestions = current[-200:]
        from app.models.user import User as UserModel

        await self.db.execute(
            update(UserModel)
            .where(UserModel.id == user.id)
            .values(dismissed_suggestions=user.dismissed_suggestions)
        )
        await self.db.commit()

    async def summary(self, user: User) -> Summary:
        now = datetime.now(UTC)
        week_start = now - timedelta(days=7)
        completed = await self.db.scalar(
            select(func.count(CalendarItem.id)).where(
                CalendarItem.user_id == user.id,
                CalendarItem.status == ItemStatus.COMPLETED,
                CalendarItem.updated_at >= week_start,
            )
        )
        focus = await self.db.scalar(
            select(func.coalesce(func.sum(FocusSession.accumulated_seconds), 0)).where(
                FocusSession.user_id == user.id,
                FocusSession.started_at >= week_start,
            )
        )
        blocks = await self.db.scalar(
            select(func.count(TimeBlock.id)).where(TimeBlock.user_id == user.id)
        )
        habits = await self.db.scalar(
            select(func.count(HabitLog.id)).where(
                HabitLog.user_id == user.id,
                HabitLog.log_date >= week_start.date(),
                HabitLog.count > 0,
            )
        )
        overdue = await self.db.scalar(
            select(func.count(CalendarItem.id)).where(
                CalendarItem.user_id == user.id,
                CalendarItem.due_at < now,
                CalendarItem.status.in_([ItemStatus.PENDING, ItemStatus.IN_PROGRESS]),
            )
        )
        return Summary(
            completed_this_week=int(completed or 0),
            focus_minutes_this_week=int(focus or 0) // 60,
            planned_blocks=int(blocks or 0),
            habit_completions=int(habits or 0),
            overdue_count=int(overdue or 0),
        )


__all__ = ["InsightsService"]

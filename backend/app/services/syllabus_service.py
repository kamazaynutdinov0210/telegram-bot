"""Syllabus import: parse CSV/JSON into drafts, then create only approved items."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.calendar_item import ItemPriority, ItemType
from app.models.user import User
from app.schemas.calendar import CalendarItemCreate, CalendarItemResponse
from app.schemas.syllabus import SyllabusCandidate, SyllabusImportRequest, SyllabusPreview
from app.services.calendar_service import CalendarService

_TYPE_ALIASES = {
    "assignment": ItemType.ASSIGNMENT,
    "homework": ItemType.ASSIGNMENT,
    "exam": ItemType.EXAM,
    "test": ItemType.EXAM,
    "task": ItemType.TASK,
    "event": ItemType.EVENT,
}


class SyllabusService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.calendar = CalendarService(db, settings)

    @staticmethod
    def _dt(value) -> datetime | None:
        if not value:
            return None
        text = str(value).strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                parsed = datetime.strptime(text, "%Y-%m-%d").replace(hour=23, minute=59)
            except ValueError:
                return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)

    @staticmethod
    def _type(value) -> ItemType:
        return _TYPE_ALIASES.get(str(value or "").strip().lower(), ItemType.ASSIGNMENT)

    @staticmethod
    def _priority(value) -> ItemPriority:
        text = str(value or "").strip().lower()
        if text in {p.value for p in ItemPriority}:
            return ItemPriority(text)
        return ItemPriority.MEDIUM

    def parse(self, filename: str, content: bytes) -> SyllabusPreview:
        ext = Path(filename or "").suffix.lower().lstrip(".")
        if ext not in {"csv", "json"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only CSV or JSON syllabi are supported. PDF extraction is not enabled.",
            )
        if len(content) > self.settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File too large.",
            )

        rows: list[dict] = []
        warnings: list[str] = []
        try:
            if ext == "json":
                data = json.loads(content.decode("utf-8"))
                if isinstance(data, dict):
                    data = data.get("items", [])
                if not isinstance(data, list):
                    raise ValueError("JSON must be a list")
                rows = [row for row in data if isinstance(row, dict)]
            else:
                reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
                rows = [dict(row) for row in reader]
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid syllabus: {exc}",
            ) from exc

        candidates: list[SyllabusCandidate] = []
        skipped = 0
        for index, row in enumerate(rows):
            title = str(
                row.get("title") or row.get("name") or row.get("assignment") or ""
            ).strip()
            if not title:
                skipped += 1
                continue
            due = self._dt(row.get("due_at") or row.get("due") or row.get("date"))
            item_warnings = [] if due else ["No parseable due date — review before importing"]
            confidence = 0.6 + (0.3 if due else 0) + (0.1 if row.get("course") else 0)
            candidates.append(
                SyllabusCandidate(
                    index=index,
                    title=title[:255],
                    item_type=self._type(row.get("type")),
                    due_at=due,
                    course_name=(str(row["course"]).strip()[:120] if row.get("course") else None),
                    priority=self._priority(row.get("priority")),
                    description=(
                        str(row["description"]).strip()[:1000]
                        if row.get("description") else None
                    ),
                    confidence=round(min(confidence, 1.0), 2),
                    warnings=item_warnings,
                )
            )

        if not candidates:
            warnings.append("No usable rows found.")
        return SyllabusPreview(
            filename=filename,
            candidates=candidates,
            skipped=skipped,
            warnings=warnings,
        )

    async def import_items(
        self,
        user: User,
        payload: SyllabusImportRequest,
    ) -> list[CalendarItemResponse]:
        created: list[CalendarItemResponse] = []
        for raw in payload.candidates:
            title = str(raw.get("title") or "").strip()
            if not title:
                continue
            due = self._dt(raw.get("due_at"))
            body = CalendarItemCreate(
                title=title[:255],
                description=(str(raw["description"])[:1000] if raw.get("description") else None),
                item_type=self._type(raw.get("item_type")),
                priority=self._priority(raw.get("priority")),
                due_at=due,
                course_name=(str(raw["course_name"])[:120] if raw.get("course_name") else None),
            )
            created.append(await self.calendar.create_item(user, body))
        return created


__all__ = ["SyllabusService"]

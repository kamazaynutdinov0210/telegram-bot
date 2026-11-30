"""Syllabus import API: parse to drafts, then import approved rows."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.calendar import CalendarItemResponse
from app.schemas.syllabus import SyllabusImportRequest, SyllabusPreview
from app.services.syllabus_service import SyllabusService

router = APIRouter(prefix="/syllabus", tags=["syllabus"])


def _service(db: AsyncSession, settings: Settings) -> SyllabusService:
    return SyllabusService(db, settings)


@router.post("/parse", response_model=SyllabusPreview)
async def parse_syllabus(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SyllabusPreview:
    content = await file.read(settings.max_file_size_bytes + 1)
    return _service(db, settings).parse(file.filename or "syllabus", content)


@router.post("/import", response_model=list[CalendarItemResponse])
async def import_syllabus(
    body: SyllabusImportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CalendarItemResponse]:
    return await _service(db, settings).import_items(current_user, body)

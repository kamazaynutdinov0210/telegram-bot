"""Knowledge vault API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.notes import (
    NoteCreate,
    NoteLinkCreate,
    NoteResponse,
    NoteSearchResponse,
    NoteUpdate,
)
from app.services.note_service import NoteService

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("", response_model=list[NoteResponse])
async def list_notes(
    folder: str | None = Query(default=None),
    favorite: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NoteResponse]:
    return await NoteService(db).list_notes(current_user, folder=folder, favorite=favorite)


@router.post("", response_model=NoteResponse, status_code=201)
async def create_note(
    body: NoteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    return await NoteService(db).create(current_user, body)


@router.get("/search", response_model=NoteSearchResponse)
async def search_notes(
    q: str = Query(..., min_length=2),
    tag: str | None = Query(default=None),
    folder: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteSearchResponse:
    return await NoteService(db).search(current_user, q, tag=tag, folder=folder)


@router.get("/templates")
async def note_templates() -> list[dict]:
    return [template.model_dump() for template in NoteService.templates()]


@router.get("/backlinks/{target_type}/{target_id}", response_model=list[NoteResponse])
async def get_backlinks(
    target_type: str,
    target_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NoteResponse]:
    return await NoteService(db).backlinks(current_user, target_type, target_id)


@router.get("/{note_id}", response_model=NoteResponse)
async def get_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    return await NoteService(db).get(current_user, note_id)


@router.patch("/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: UUID,
    body: NoteUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    return await NoteService(db).update(current_user, note_id, body)


@router.delete("/{note_id}", status_code=204)
async def delete_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await NoteService(db).delete(current_user, note_id)


@router.get("/{note_id}/export", response_class=PlainTextResponse)
async def export_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> str:
    service = NoteService(db)
    note = await service._owned(current_user, note_id)
    return service.export_markdown(note)


@router.post("/{note_id}/links", response_model=NoteResponse)
async def add_note_link(
    note_id: UUID,
    body: NoteLinkCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    return await NoteService(db).add_link(current_user, note_id, body)


@router.delete("/{note_id}/links/{target_type}/{target_id}", response_model=NoteResponse)
async def remove_note_link(
    note_id: UUID,
    target_type: str,
    target_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NoteResponse:
    return await NoteService(db).remove_link(current_user, note_id, target_type, target_id)

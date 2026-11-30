"""Knowledge vault: notes, tags, folders, links, backlinks, search and export."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.note import Note, NoteLink
from app.models.user import User
from app.schemas.notes import (
    NoteCreate,
    NoteLinkCreate,
    NoteResponse,
    NoteSearchResponse,
    NoteTemplate,
    NoteUpdate,
)

TEMPLATES = [
    NoteTemplate(
        name="Lecture notes",
        title="Lecture — ",
        content="## Key points\n\n- \n\n## Questions\n\n- \n",
    ),
    NoteTemplate(
        name="Assignment brief",
        title="Assignment — ",
        content="## Requirements\n\n- \n\n## Submission checklist\n\n- [ ] \n",
    ),
    NoteTemplate(
        name="Meeting",
        title="Meeting — ",
        content="## Attendees\n\n- \n\n## Decisions\n\n- \n\n## Action items\n\n- [ ] \n",
    ),
]


class NoteService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    @staticmethod
    def _response(note: Note) -> NoteResponse:
        return NoteResponse(
            id=note.id,
            user_id=note.user_id,
            title=note.title,
            content=note.content,
            tags=note.tags or [],
            folder=note.folder,
            favorite=bool(note.favorite),
            created_at=note.created_at,
            updated_at=note.updated_at,
            links=[
                {"target_type": link.target_type, "target_id": str(link.target_id)}
                for link in note.links
            ],
        )

    async def _owned(self, user: User, note_id: UUID) -> Note:
        note = (
            await self.db.execute(
                select(Note)
                .options(selectinload(Note.links))
                .where(Note.id == note_id, Note.user_id == user.id)
            )
        ).scalar_one_or_none()
        if note is None:
            raise HTTPException(status_code=404, detail="Note not found.")
        return note

    async def create(self, user: User, payload: NoteCreate) -> NoteResponse:
        note = Note(
            user_id=user.id,
            title=payload.title.strip(),
            content=payload.content,
            tags=payload.tags[:20],
            folder=payload.folder,
            favorite=payload.favorite,
        )
        self.db.add(note)
        await self.db.commit()
        return await self.get(user, note.id)

    async def list_notes(
        self,
        user: User,
        *,
        folder: str | None = None,
        favorite: bool | None = None,
        limit: int = 50,
    ) -> list[NoteResponse]:
        stmt = select(Note).where(Note.user_id == user.id)
        if folder:
            stmt = stmt.where(Note.folder == folder)
        if favorite is not None:
            stmt = stmt.where(Note.favorite.is_(favorite))
        rows = (
            await self.db.execute(
                stmt.options(selectinload(Note.links))
                .order_by(Note.updated_at.desc())
                .limit(limit)
            )
        ).scalars().all()
        return [self._response(note) for note in rows]

    async def get(self, user: User, note_id: UUID) -> NoteResponse:
        return self._response(await self._owned(user, note_id))

    async def update(self, user: User, note_id: UUID, payload: NoteUpdate) -> NoteResponse:
        note = await self._owned(user, note_id)
        data = payload.model_dump(exclude_unset=True)
        if "tags" in data and data["tags"] is not None:
            data["tags"] = data["tags"][:20]
        for key, value in data.items():
            setattr(note, key, value)
        await self.db.commit()
        return self._response(note)

    async def delete(self, user: User, note_id: UUID) -> None:
        note = await self._owned(user, note_id)
        await self.db.delete(note)
        await self.db.commit()

    async def search(
        self,
        user: User,
        query: str,
        *,
        tag: str | None = None,
        folder: str | None = None,
        limit: int = 50,
    ) -> NoteSearchResponse:
        query = query.strip()
        if len(query) < 2:
            raise HTTPException(status_code=400, detail="Query must be at least 2 characters.")
        pattern = f"%{query}%"
        conditions = [
            Note.user_id == user.id,
            or_(Note.title.ilike(pattern), Note.content.ilike(pattern)),
        ]
        if folder:
            conditions.append(Note.folder == folder)
        total = await self.db.scalar(select(func.count(Note.id)).where(*conditions))
        rows = (
            await self.db.execute(
                select(Note)
                .options(selectinload(Note.links))
                .where(*conditions)
                .order_by(Note.updated_at.desc())
                .limit(limit)
            )
        ).scalars().all()
        results = [self._response(note) for note in rows]
        if tag:
            results = [r for r in results if tag.lower() in [t.lower() for t in r.tags]]
        return NoteSearchResponse(total=int(total or 0), results=results)

    async def add_link(self, user: User, note_id: UUID, payload: NoteLinkCreate) -> NoteResponse:
        note = await self._owned(user, note_id)
        duplicate = (
            await self.db.execute(
                select(NoteLink).where(
                    NoteLink.user_id == user.id,
                    NoteLink.note_id == note.id,
                    NoteLink.target_type == payload.target_type,
                    NoteLink.target_id == payload.target_id,
                )
            )
        ).scalar_one_or_none()
        if duplicate is None:
            self.db.add(
                NoteLink(
                    user_id=user.id,
                    note_id=note.id,
                    target_type=payload.target_type,
                    target_id=payload.target_id,
                )
            )
            await self.db.commit()
        await self.db.refresh(note, ["links"])
        return self._response(note)

    async def remove_link(
        self,
        user: User,
        note_id: UUID,
        target_type: str,
        target_id: UUID,
    ) -> NoteResponse:
        note = await self._owned(user, note_id)
        link = (
            await self.db.execute(
                select(NoteLink).where(
                    NoteLink.user_id == user.id,
                    NoteLink.note_id == note.id,
                    NoteLink.target_type == target_type,
                    NoteLink.target_id == target_id,
                )
            )
        ).scalar_one_or_none()
        if link:
            await self.db.delete(link)
            await self.db.commit()
        await self.db.refresh(note, ["links"])
        return self._response(note)

    async def backlinks(
        self,
        user: User,
        target_type: str,
        target_id: UUID,
    ) -> list[NoteResponse]:
        rows = (
            await self.db.execute(
                select(Note)
                .options(selectinload(Note.links))
                .join(NoteLink, NoteLink.note_id == Note.id)
                .where(
                    NoteLink.user_id == user.id,
                    NoteLink.target_type == target_type,
                    NoteLink.target_id == target_id,
                )
                .order_by(Note.updated_at.desc())
            )
        ).scalars().all()
        return [self._response(note) for note in rows]

    @staticmethod
    def export_markdown(note: Note) -> str:
        parts = [f"# {note.title}", ""]
        if note.tags:
            parts.append("Tags: " + ", ".join(note.tags))
            parts.append("")
        parts.append(note.content)
        return "\n".join(parts)

    @staticmethod
    def templates() -> list[NoteTemplate]:
        return TEMPLATES


__all__ = ["NoteService"]

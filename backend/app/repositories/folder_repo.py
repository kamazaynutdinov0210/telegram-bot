from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attachment import Attachment
from app.models.folder import Folder


class FolderRepository:
    """Data-access layer for folders. Every query is scoped to the owner."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, folder: Folder) -> Folder:
        self.db.add(folder)
        await self.db.flush()
        return folder

    async def get_owned(self, user_id: UUID, folder_id: UUID) -> Folder | None:
        stmt = select(Folder).where(Folder.id == folder_id, Folder.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: UUID) -> list[Folder]:
        stmt = (
            select(Folder)
            .where(Folder.user_id == user_id)
            .order_by(Folder.created_at.asc(), Folder.name.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def sibling_name_exists(
        self,
        user_id: UUID,
        parent_id: UUID | None,
        name: str,
        *,
        exclude_id: UUID | None = None,
    ) -> bool:
        stmt = select(Folder.id).where(
            Folder.user_id == user_id,
            func.lower(Folder.name) == name.strip().lower(),
        )
        if parent_id is None:
            stmt = stmt.where(Folder.parent_id.is_(None))
        else:
            stmt = stmt.where(Folder.parent_id == parent_id)
        if exclude_id is not None:
            stmt = stmt.where(Folder.id != exclude_id)
        result = await self.db.execute(stmt.limit(1))
        return result.scalar_one_or_none() is not None

    async def count_children(self, user_id: UUID, folder_id: UUID) -> int:
        stmt = select(func.count(Folder.id)).where(
            Folder.user_id == user_id,
            Folder.parent_id == folder_id,
        )
        result = await self.db.execute(stmt)
        return int(result.scalar_one())

    async def count_attachments(self, user_id: UUID, folder_id: UUID) -> int:
        # Include soft-deleted metadata: deleting a folder must never silently
        # discard a file record that still exists.
        stmt = select(func.count(Attachment.id)).where(
            Attachment.user_id == user_id,
            Attachment.folder_id == folder_id,
        )
        result = await self.db.execute(stmt)
        return int(result.scalar_one())

    async def child_counts_for_user(self, user_id: UUID) -> dict[UUID, int]:
        stmt = (
            select(Folder.parent_id, func.count(Folder.id))
            .where(Folder.user_id == user_id, Folder.parent_id.is_not(None))
            .group_by(Folder.parent_id)
        )
        result = await self.db.execute(stmt)
        return {
            parent_id: int(count)
            for parent_id, count in result.all()
            if parent_id is not None
        }

    async def attachment_counts_for_user(self, user_id: UUID) -> dict[UUID, int]:
        stmt = (
            select(Folder.id, func.count(Attachment.id))
            .outerjoin(
                Attachment,
                (Attachment.folder_id == Folder.id) & (Attachment.user_id == user_id),
            )
            .where(Folder.user_id == user_id)
            .group_by(Folder.id)
        )
        result = await self.db.execute(stmt)
        return {folder_id: int(count) for folder_id, count in result.all()}

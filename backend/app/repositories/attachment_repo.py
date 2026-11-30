from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attachment import Attachment
from app.models.user import User


class AttachmentRepository:
    """Data-access layer for Attachment records with strict ownership checks."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, attachment: Attachment) -> Attachment:
        self.db.add(attachment)
        await self.db.flush()
        return attachment

    async def get_owned(
        self,
        user_id: UUID,
        attachment_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> Attachment | None:
        stmt = select(Attachment).where(
            Attachment.id == attachment_id,
            Attachment.user_id == user_id,
        )
        if not include_deleted:
            stmt = stmt.where(Attachment.is_deleted.is_(False))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_for_token(self, attachment_id: UUID) -> Attachment | None:
        stmt = select(Attachment).where(
            Attachment.id == attachment_id,
            Attachment.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def count_active_for_item(self, item_id: UUID) -> int:
        stmt = select(func.count(Attachment.id)).where(
            Attachment.item_id == item_id,
            Attachment.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return int(result.scalar_one())

    async def list_for_item(self, user_id: UUID, item_id: UUID) -> list[Attachment]:
        stmt = (
            select(Attachment)
            .where(
                Attachment.user_id == user_id,
                Attachment.item_id == item_id,
                Attachment.is_deleted.is_(False),
            )
            .order_by(Attachment.created_at.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Attachment]:
        stmt = select(Attachment).where(
            Attachment.user_id == user_id,
            Attachment.is_deleted.is_(False),
        )
        if search:
            stmt = stmt.where(Attachment.display_name.ilike(f"%{search.strip()}%"))
        stmt = stmt.order_by(Attachment.created_at.desc()).limit(limit).offset(offset)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def lock_user_for_quota(self, user_id: UUID) -> None:
        """Lock the user row so concurrent uploads for one user are serialized.

        PostgreSQL honours ``FOR UPDATE`` and waits for any concurrent upload's
        transaction to commit before returning, so the subsequent quota sum sees
        the other upload's committed bytes. On SQLite (tests) SQLAlchemy omits the
        clause and the database's own write serialization applies.
        """
        stmt = select(User.id).where(User.id == user_id).with_for_update()
        await self.db.execute(stmt)

    async def sum_active_size_for_user(self, user_id: UUID) -> int:
        stmt = select(func.coalesce(func.sum(Attachment.size_bytes), 0)).where(
            Attachment.user_id == user_id,
            Attachment.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return int(result.scalar_one())

    async def count_active_for_user(self, user_id: UUID) -> int:
        stmt = select(func.count(Attachment.id)).where(
            Attachment.user_id == user_id,
            Attachment.is_deleted.is_(False),
        )
        result = await self.db.execute(stmt)
        return int(result.scalar_one())

    async def usage_by_extension_for_user(
        self,
        user_id: UUID,
    ) -> list[tuple[str, int, int]]:
        stmt = (
            select(
                Attachment.file_extension,
                func.count(Attachment.id),
                func.coalesce(func.sum(Attachment.size_bytes), 0),
            )
            .where(
                Attachment.user_id == user_id,
                Attachment.is_deleted.is_(False),
            )
            .group_by(Attachment.file_extension)
            .order_by(Attachment.file_extension.asc())
        )
        result = await self.db.execute(stmt)
        return [(ext, int(count), int(size)) for ext, count, size in result.all()]

    async def list_purgable(self, cutoff: datetime) -> list[Attachment]:
        stmt = select(Attachment).where(
            Attachment.is_deleted.is_(True),
            Attachment.deleted_at.is_not(None),
            Attachment.deleted_at <= cutoff,
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

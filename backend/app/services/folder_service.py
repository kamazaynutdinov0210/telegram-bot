from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.folder import Folder, normalize_folder_name
from app.models.user import User
from app.repositories.folder_repo import FolderRepository
from app.schemas.folder import FolderResponse, FolderUpdate


class FolderService:
    """Folder tree business rules: ownership, uniqueness, cycles and safe deletes."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = FolderRepository(db)

    @staticmethod
    def _to_response(
        folder: Folder,
        *,
        attachment_count: int = 0,
        child_count: int = 0,
    ) -> FolderResponse:
        return FolderResponse(
            id=folder.id,
            user_id=folder.user_id,
            name=folder.name,
            parent_id=folder.parent_id,
            attachment_count=attachment_count,
            child_count=child_count,
            created_at=folder.created_at,
            updated_at=folder.updated_at,
        )

    async def _owned(self, user: User, folder_id: UUID) -> Folder:
        folder = await self.repo.get_owned(user.id, folder_id)
        if folder is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Folder not found.",
            )
        return folder

    @staticmethod
    def _normalize(name: str) -> str:
        try:
            return normalize_folder_name(name)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    async def _validate_parent(
        self,
        user: User,
        folder_id: UUID | None,
        parent_id: UUID | None,
    ) -> Folder | None:
        if parent_id is None:
            return None
        if folder_id is not None and parent_id == folder_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A folder cannot be its own parent.",
            )
        parent = await self.repo.get_owned(user.id, parent_id)
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent folder not found.",
            )
        if folder_id is not None:
            # Walk upwards from the candidate parent: if we reach the folder
            # being moved, the candidate is one of its descendants.
            cursor = parent
            seen: set[UUID] = set()
            while cursor.parent_id is not None:
                if cursor.parent_id == folder_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="A folder cannot be moved into its own descendant.",
                    )
                if cursor.id in seen:
                    break
                seen.add(cursor.id)
                ancestor = await self.repo.get_owned(user.id, cursor.parent_id)
                if ancestor is None:
                    break
                cursor = ancestor
        return parent

    async def create(self, user: User, name: str, parent_id: UUID | None) -> FolderResponse:
        normalized = self._normalize(name)
        parent = await self._validate_parent(user, None, parent_id)
        if await self.repo.sibling_name_exists(
            user.id,
            parent.id if parent else None,
            normalized,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A folder with this name already exists at this level.",
            )

        folder = Folder(
            user_id=user.id,
            name=normalized,
            parent_id=parent.id if parent else None,
        )
        await self.repo.create(folder)
        await self.db.commit()
        await self.db.refresh(folder)
        return self._to_response(folder)

    async def list_folders(self, user: User) -> list[FolderResponse]:
        folders = await self.repo.list_for_user(user.id)
        attachment_counts = await self.repo.attachment_counts_for_user(user.id)
        child_counts = await self.repo.child_counts_for_user(user.id)
        return [
            self._to_response(
                folder,
                attachment_count=attachment_counts.get(folder.id, 0),
                child_count=child_counts.get(folder.id, 0),
            )
            for folder in folders
        ]

    async def update(
        self,
        user: User,
        folder_id: UUID,
        payload: FolderUpdate,
    ) -> FolderResponse:
        folder = await self._owned(user, folder_id)
        data = payload.model_dump(exclude_unset=True)
        final_name = self._normalize(data["name"]) if data.get("name") is not None else folder.name
        final_parent_id = folder.parent_id
        if "parent_id" in data:
            final_parent_id = data["parent_id"]

        parent_changed = final_parent_id != folder.parent_id
        name_changed = final_name != folder.name
        if "parent_id" in data:
            parent = await self._validate_parent(user, folder.id, final_parent_id)
            final_parent_id = parent.id if parent else None
            parent_changed = final_parent_id != folder.parent_id

        if (name_changed or parent_changed) and await self.repo.sibling_name_exists(
            user.id,
            final_parent_id,
            final_name,
            exclude_id=folder.id,
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A folder with this name already exists at this level.",
            )

        if name_changed or parent_changed:
            folder.name = final_name
            folder.parent_id = final_parent_id
            await self.db.commit()
            await self.db.refresh(folder)

        return await self._response_for(user, folder)

    async def delete(self, user: User, folder_id: UUID) -> None:
        folder = await self._owned(user, folder_id)
        if await self.repo.count_attachments(user.id, folder.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Folder is not empty: move or delete its files first.",
            )
        if await self.repo.count_children(user.id, folder.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Folder is not empty: delete its subfolders first.",
            )
        await self.db.delete(folder)
        await self.db.commit()

    async def _response_for(self, user: User, folder: Folder) -> FolderResponse:
        attachment_counts = await self.repo.attachment_counts_for_user(user.id)
        child_counts = await self.repo.child_counts_for_user(user.id)
        return self._to_response(
            folder,
            attachment_count=attachment_counts.get(folder.id, 0),
            child_count=child_counts.get(folder.id, 0),
        )

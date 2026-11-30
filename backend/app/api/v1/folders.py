from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.attachment import AttachmentResponse
from app.schemas.folder import (
    AttachmentFolderMoveRequest,
    FolderCreate,
    FolderResponse,
    FolderUpdate,
    StorageUsageResponse,
)
from app.services.attachment_service import AttachmentService
from app.services.folder_service import FolderService

router = APIRouter(tags=["folders"])


@router.get("/folders", response_model=list[FolderResponse])
async def list_folders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[FolderResponse]:
    return await FolderService(db=db).list_folders(current_user)


@router.post(
    "/folders",
    response_model=FolderResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_folder(
    body: FolderCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FolderResponse:
    return await FolderService(db=db).create(current_user, body.name, body.parent_id)


@router.patch("/folders/{folder_id}", response_model=FolderResponse)
async def update_folder(
    folder_id: UUID,
    body: FolderUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FolderResponse:
    return await FolderService(db=db).update(current_user, folder_id, body)


@router.delete("/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await FolderService(db=db).delete(current_user, folder_id)


@router.patch("/attachments/{attachment_id}/folder", response_model=AttachmentResponse)
async def move_attachment_to_folder(
    attachment_id: UUID,
    body: AttachmentFolderMoveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AttachmentResponse:
    return await AttachmentService(db=db, settings=settings).move_to_folder(
        current_user,
        attachment_id,
        body.folder_id,
    )


@router.get("/storage/usage", response_model=StorageUsageResponse)
async def get_storage_usage(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StorageUsageResponse:
    return await AttachmentService(db=db, settings=settings).get_storage_usage(current_user)

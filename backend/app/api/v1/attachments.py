from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import bearer_scheme, get_current_user
from app.core.config import Settings, get_settings
from app.core.security import SecurityError, decode_access_token, sanitize_display_name
from app.db.session import get_db
from app.models.attachment import AttachmentPurpose
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.attachment import (
    AttachmentPurposeRequest,
    AttachmentRenameRequest,
    AttachmentResponse,
)
from app.services.attachment_service import AttachmentService

router = APIRouter(tags=["attachments"])


async def _optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_access_token(
            credentials.credentials,
            secret_key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
        # Purpose-scoped tokens (e.g. the OAuth state) travel in URLs and
        # must never work as API session tokens.
        if payload.get("purpose"):
            raise SecurityError("Token is not a session token.")
        user_id = UUID(payload["sub"])
    except (SecurityError, KeyError, ValueError):
        return None
    return await UserRepository(db).get_by_id(user_id)


@router.post(
    "/items/{item_id}/attachments",
    response_model=AttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_attachment(
    item_id: UUID,
    file: UploadFile = File(...),
    display_name: str | None = Form(default=None),
    purpose: AttachmentPurpose = Form(default=AttachmentPurpose.REFERENCE),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AttachmentResponse:
    content = await file.read(settings.max_file_size_bytes + 1)
    service = AttachmentService(db=db, settings=settings)
    return await service.upload_for_item(
        current_user,
        item_id,
        filename=file.filename or "attachment",
        content=content,
        display_name=display_name,
        purpose=purpose,
    )


@router.get("/items/{item_id}/attachments", response_model=list[AttachmentResponse])
async def list_item_attachments(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[AttachmentResponse]:
    return await AttachmentService(db=db, settings=settings).list_for_item(current_user, item_id)


@router.get("/attachments", response_model=list[AttachmentResponse])
async def list_all_attachments(
    search: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[AttachmentResponse]:
    return await AttachmentService(db=db, settings=settings).list_all_for_user(
        current_user,
        search=search,
    )


@router.patch("/attachments/{attachment_id}", response_model=AttachmentResponse)
async def rename_attachment(
    attachment_id: UUID,
    body: AttachmentRenameRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AttachmentResponse:
    return await AttachmentService(db=db, settings=settings).rename_attachment(
        current_user,
        attachment_id,
        body.display_name,
    )


@router.patch("/attachments/{attachment_id}/purpose", response_model=AttachmentResponse)
async def set_attachment_purpose(
    attachment_id: UUID,
    body: AttachmentPurposeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AttachmentResponse:
    return await AttachmentService(db=db, settings=settings).set_purpose(
        current_user,
        attachment_id,
        body.purpose,
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_attachment(
    attachment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    await AttachmentService(db=db, settings=settings).delete_attachment(current_user, attachment_id)


@router.get("/attachments/{attachment_id}/download")
async def download_or_preview_attachment(
    attachment_id: UUID,
    token: str | None = Query(default=None),
    inline: bool = Query(default=False),
    current_user: User | None = Depends(_optional_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    service = AttachmentService(db=db, settings=settings)
    att, file_path, disposition = await service.resolve_download(
        attachment_id,
        token=token,
        current_user=current_user,
        inline=inline,
    )
    safe_name = sanitize_display_name(att.display_name)
    return FileResponse(
        path=file_path,
        media_type=att.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )

"""Backup export, listing, download, and verified restore."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.attachments import _optional_current_user
from app.core.config import Settings, get_settings
from app.core.security import SecurityError, verify_file_access_token
from app.db.session import get_db
from app.models.backup import Backup
from app.models.user import User
from app.schemas.backup import BackupListResponse, BackupResponse, RestorePreview
from app.services.backup_service import BackupService

router = APIRouter(prefix="/backup", tags=["backup"])


def _service(db: AsyncSession, settings: Settings) -> BackupService:
    return BackupService(db, settings)


@router.post("/export", response_model=BackupResponse, status_code=status.HTTP_201_CREATED)
async def export_backup(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BackupResponse:
    return await _service(db, settings).create_backup(current_user)


@router.get("/list", response_model=BackupListResponse)
async def list_backups(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BackupListResponse:
    return BackupListResponse(backups=await _service(db, settings).list_backups(current_user))


@router.get("/{backup_id}/download")
async def download_backup(
    backup_id: UUID,
    token: str | None = None,
    current_user: User | None = Depends(_optional_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    service = _service(db, settings)
    backup = None
    if token:
        try:
            claims = verify_file_access_token(
                token, backup_id, settings.FILE_TOKEN_SECRET
            )
            uid = UUID(claims["uid"])
        except (SecurityError, KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired backup token.",
            ) from exc
        backup = (
            await db.execute(
                select(Backup).where(Backup.id == backup_id, Backup.user_id == uid)
            )
        ).scalar_one_or_none()
    elif current_user is not None:
        backup = await service.get_owned_backup(current_user, backup_id)

    if backup is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Backup not found.")
    try:
        path = service.storage.open_path(backup.storage_key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Backup file unavailable.",
        ) from exc
    return FileResponse(
        path=path,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="chronomate-backup-{backup_id}.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/{backup_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_backup(
    backup_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    await _service(db, settings).delete_backup(current_user, backup_id)


@router.post("/restore/preview", response_model=RestorePreview)
async def restore_preview(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RestorePreview:
    content = await file.read(settings.max_backup_size_bytes + 1)
    return await _service(db, settings).preview_restore(current_user, content)


@router.post("/restore/apply")
async def restore_apply(
    file: UploadFile = File(...),
    strategy: str = Form(default="skip"),
    confirm: bool = Form(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    content = await file.read(settings.max_backup_size_bytes + 1)
    return await _service(db, settings).restore(
        current_user,
        content,
        strategy=strategy,
        confirm=confirm,
    )

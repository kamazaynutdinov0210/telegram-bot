from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    SecurityError,
    create_file_access_token,
    sanitize_display_name,
    verify_file_access_token,
)
from app.models.attachment import Attachment, AttachmentPurpose
from app.models.user import User
from app.repositories.attachment_repo import AttachmentRepository
from app.repositories.folder_repo import FolderRepository
from app.repositories.item_repo import CalendarItemRepository
from app.schemas.attachment import AttachmentResponse
from app.schemas.folder import StorageExtensionUsage, StorageUsageResponse
from app.services.storage_service import PrivateFileStorage

_CANONICAL_MIME_BY_EXT: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}

_PREVIEWABLE_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp", "txt", "md", "csv"}


def validate_file_content(extension: str, content: bytes) -> str:
    """
    Verify file signature / magic bytes match the declared extension and return canonical MIME.
    """
    ext = extension.lower().lstrip(".")
    if ext == "pdf":
        if not content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match PDF signature.",
            )
    elif ext == "png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match PNG signature.",
            )
    elif ext in ("jpg", "jpeg"):
        if not content.startswith(b"\xff\xd8\xff"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match JPEG signature.",
            )
    elif ext == "webp":
        if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content does not match WEBP signature.",
            )
    elif ext in ("docx", "xlsx", "pptx"):
        if not content.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File content does not match {ext.upper()} container signature.",
            )
    elif ext in ("txt", "md", "csv"):
        if b"\x00" in content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Binary content is not allowed for text documents.",
            )
        try:
            content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Text documents must be valid UTF-8.",
            ) from exc

    return _CANONICAL_MIME_BY_EXT.get(ext, "application/octet-stream")


class AttachmentService:
    """Secure attachment upload, validation, renaming, streaming, and deletion."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.repo = AttachmentRepository(db)
        self.item_repo = CalendarItemRepository(db)
        self.storage = PrivateFileStorage(settings.storage_root_path)

    def to_response(self, att: Attachment, user_id: UUID) -> AttachmentResponse:
        preview_tok = create_file_access_token(
            attachment_id=att.id,
            user_id=user_id,
            secret_key=self.settings.FILE_TOKEN_SECRET,
            ttl_seconds=self.settings.FILE_TOKEN_TTL_SECONDS,
            disposition="inline",
        )
        download_tok = create_file_access_token(
            attachment_id=att.id,
            user_id=user_id,
            secret_key=self.settings.FILE_TOKEN_SECRET,
            ttl_seconds=self.settings.FILE_TOKEN_TTL_SECONDS,
            disposition="attachment",
        )
        prefix = self.settings.API_V1_PREFIX
        return AttachmentResponse(
            id=att.id,
            item_id=att.item_id,
            folder_id=att.folder_id,
            display_name=att.display_name,
            original_filename=att.original_filename,
            mime_type=att.mime_type,
            file_extension=att.file_extension,
            size_bytes=att.size_bytes,
            sha256_checksum=att.sha256_checksum,
            purpose=att.purpose,
            created_at=att.created_at,
            updated_at=att.updated_at,
            preview_url=f"{prefix}/attachments/{att.id}/download?token={preview_tok}&inline=1",
            download_url=f"{prefix}/attachments/{att.id}/download?token={download_tok}",
            previewable=att.file_extension.lower() in _PREVIEWABLE_EXTENSIONS,
        )

    def _quota_bytes(self, user: User) -> int:
        override = user.storage_quota_bytes
        return int(override) if override is not None else self.settings.storage_quota_bytes

    async def _enforce_quota(self, user: User, extra_bytes: int) -> None:
        # Serialize quota checks per user. The row lock is released on commit
        # (success) or rollback (validation/quota failure) in the surrounding
        # request/bot session, so concurrent uploads cannot both see stale usage.
        await self.repo.lock_user_for_quota(user.id)
        quota = self._quota_bytes(user)
        used = await self.repo.sum_active_size_for_user(user.id)
        projected = used + extra_bytes
        if projected > quota:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    f"Storage quota exceeded: uploading {extra_bytes} bytes would use "
                    f"{projected} of {quota} bytes ({max(quota - used, 0)} bytes free)."
                ),
            )

    async def upload_for_item(
        self,
        user: User,
        item_id: UUID,
        *,
        filename: str,
        content: bytes,
        display_name: str | None = None,
        telegram_file_id: str | None = None,
        telegram_file_unique_id: str | None = None,
        purpose: AttachmentPurpose = AttachmentPurpose.REFERENCE,
    ) -> AttachmentResponse:
        item = await self.item_repo.get_owned(user.id, item_id)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Calendar item not found.",
            )

        existing_count = await self.repo.count_active_for_item(item.id)
        if existing_count >= self.settings.MAX_FILES_PER_ITEM:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum of {self.settings.MAX_FILES_PER_ITEM} files per item reached.",
            )

        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        if len(content) > self.settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {self.settings.MAX_FILE_SIZE_MB} MB.",
            )

        safe_original = sanitize_display_name(filename or "attachment")
        ext = Path(safe_original).suffix.lower().lstrip(".")
        if not ext or ext not in self.settings.allowed_extensions_set:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported file extension '.{ext or 'none'}'.",
            )

        canonical_mime = validate_file_content(ext, content)
        final_display = sanitize_display_name(display_name) if display_name else safe_original
        if not Path(final_display).suffix:
            final_display = f"{final_display}.{ext}"

        # Check the user's real usage before writing any bytes to disk.
        await self._enforce_quota(user, len(content))

        storage_key, checksum = self.storage.save_bytes(user.id, content)
        att = Attachment(
            user_id=user.id,
            item_id=item.id,
            display_name=final_display,
            original_filename=safe_original,
            mime_type=canonical_mime,
            file_extension=ext,
            size_bytes=len(content),
            sha256_checksum=checksum,
            storage_key=storage_key,
            purpose=purpose,
            telegram_file_id=telegram_file_id,
            telegram_file_unique_id=telegram_file_unique_id,
        )
        try:
            await self.repo.create(att)
            await self.db.commit()
            await self.db.refresh(att)
        except Exception:
            self.storage.delete(storage_key)
            raise

        return self.to_response(att, user.id)

    async def list_for_item(self, user: User, item_id: UUID) -> list[AttachmentResponse]:
        item = await self.item_repo.get_owned(user.id, item_id)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Calendar item not found.",
            )
        attachments = await self.repo.list_for_item(user.id, item.id)
        return [self.to_response(att, user.id) for att in attachments]

    async def list_all_for_user(
        self,
        user: User,
        *,
        search: str | None = None,
    ) -> list[AttachmentResponse]:
        attachments = await self.repo.list_for_user(user.id, search=search)
        return [self.to_response(att, user.id) for att in attachments]

    async def move_to_folder(
        self,
        user: User,
        attachment_id: UUID,
        folder_id: UUID | None,
    ) -> AttachmentResponse:
        att = await self.repo.get_owned(user.id, attachment_id)
        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found.",
            )
        if folder_id is not None:
            folder = await FolderRepository(self.db).get_owned(user.id, folder_id)
            if folder is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Folder not found.",
                )
        att.folder_id = folder_id
        await self.db.commit()
        await self.db.refresh(att)
        return self.to_response(att, user.id)

    async def get_storage_usage(self, user: User) -> StorageUsageResponse:
        used = await self.repo.sum_active_size_for_user(user.id)
        quota = self._quota_bytes(user)
        file_count = await self.repo.count_active_for_user(user.id)
        breakdown = await self.repo.usage_by_extension_for_user(user.id)
        return StorageUsageResponse(
            used_bytes=used,
            quota_bytes=quota,
            free_bytes=max(quota - used, 0),
            file_count=file_count,
            by_extension=[
                StorageExtensionUsage(extension=ext, file_count=count, used_bytes=size)
                for ext, count, size in breakdown
            ],
        )

    async def rename_attachment(
        self,
        user: User,
        attachment_id: UUID,
        new_display_name: str,
    ) -> AttachmentResponse:
        att = await self.repo.get_owned(user.id, attachment_id)
        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found.",
            )
        sanitized = sanitize_display_name(new_display_name)
        if not Path(sanitized).suffix and att.file_extension:
            sanitized = f"{sanitized}.{att.file_extension}"
        att.display_name = sanitized
        await self.db.commit()
        await self.db.refresh(att)
        return self.to_response(att, user.id)

    async def set_purpose(
        self,
        user: User,
        attachment_id: UUID,
        purpose: AttachmentPurpose,
    ) -> AttachmentResponse:
        att = await self.repo.get_owned(user.id, attachment_id)
        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found.",
            )
        att.purpose = purpose
        await self.db.commit()
        await self.db.refresh(att)
        return self.to_response(att, user.id)

    async def delete_attachment(self, user: User, attachment_id: UUID) -> None:
        att = await self.repo.get_owned(user.id, attachment_id)
        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found.",
            )
        att.is_deleted = True
        att.deleted_at = datetime.now(UTC)
        self.storage.delete(att.storage_key)
        await self.db.commit()

    async def resolve_download(
        self,
        attachment_id: UUID,
        *,
        token: str | None,
        current_user: User | None,
        inline: bool = False,
    ) -> tuple[Attachment, Path, str]:
        """Authorize either via short-lived signed token or authenticated owner JWT."""
        att: Attachment | None = None
        if token:
            try:
                claims = verify_file_access_token(
                    token=token,
                    expected_attachment_id=attachment_id,
                    secret_key=self.settings.FILE_TOKEN_SECRET,
                )
                uid = UUID(claims["uid"])
            except (SecurityError, KeyError, ValueError) as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired attachment access token.",
                ) from exc
            att = await self.repo.get_owned(uid, attachment_id)
        elif current_user is not None:
            att = await self.repo.get_owned(current_user.id, attachment_id)
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication or signed file token required.",
            )

        if att is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment not found.",
            )

        try:
            file_path = self.storage.open_path(att.storage_key)
        except (FileNotFoundError, SecurityError) as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Attachment file content is unavailable.",
            ) from exc

        use_inline = inline and att.file_extension.lower() in _PREVIEWABLE_EXTENSIONS
        disposition = "inline" if use_inline else "attachment"
        return att, file_path, disposition

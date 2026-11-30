from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.folder import MAX_FOLDER_NAME_LENGTH, normalize_folder_name


def _validate_name(value: str) -> str:
    try:
        return normalize_folder_name(value)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=MAX_FOLDER_NAME_LENGTH)
    parent_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        return _validate_name(value)


class FolderRename(BaseModel):
    """Strict rename payload; ``FolderUpdate`` accepts rename and/or move."""

    name: str = Field(..., min_length=1, max_length=MAX_FOLDER_NAME_LENGTH)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        return _validate_name(value)


class FolderMove(BaseModel):
    """Strict move payload; ``null`` moves the folder to the root."""

    parent_id: UUID | None = None


class FolderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=MAX_FOLDER_NAME_LENGTH)
    parent_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str | None) -> str | None:
        return _validate_name(value) if value is not None else None


class FolderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    parent_id: UUID | None = None
    attachment_count: int = 0
    child_count: int = 0
    created_at: datetime
    updated_at: datetime


class AttachmentFolderMoveRequest(BaseModel):
    """Move an attachment into a folder; ``null`` moves it back to the root."""

    folder_id: UUID | None = None


class StorageExtensionUsage(BaseModel):
    extension: str
    file_count: int
    used_bytes: int


class StorageUsageResponse(BaseModel):
    used_bytes: int
    quota_bytes: int
    free_bytes: int
    file_count: int
    by_extension: list[StorageExtensionUsage] = Field(default_factory=list)

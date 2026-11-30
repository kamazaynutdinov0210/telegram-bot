"""Backup and restore schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BackupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    size_bytes: int
    sha256_checksum: str
    details: dict = Field(default_factory=dict)
    download_url: str


class BackupListResponse(BaseModel):
    backups: list[BackupResponse]


class RestorePreview(BaseModel):
    format: str
    version: int
    exported_at: str | None = None
    items: int
    attachments: int
    reminders: int
    focus_sessions: int
    conflicts: int
    warnings: list[str] = Field(default_factory=list)

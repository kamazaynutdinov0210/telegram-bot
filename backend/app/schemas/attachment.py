from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.attachment import AttachmentPurpose


class AttachmentRenameRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=180)


class AttachmentPurposeRequest(BaseModel):
    purpose: AttachmentPurpose


class AttachmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_id: UUID
    folder_id: UUID | None = None
    display_name: str
    original_filename: str
    mime_type: str
    file_extension: str
    size_bytes: int
    sha256_checksum: str
    purpose: AttachmentPurpose = AttachmentPurpose.REFERENCE
    created_at: datetime
    updated_at: datetime
    preview_url: str
    download_url: str
    previewable: bool

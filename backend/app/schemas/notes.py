"""Knowledge vault schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(default="", max_length=50000)
    tags: list[str] = Field(default_factory=list)
    folder: str | None = Field(default=None, max_length=120)
    favorite: bool = False


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, max_length=50000)
    tags: list[str] | None = None
    folder: str | None = None
    favorite: bool | None = None


class NoteLinkCreate(BaseModel):
    target_type: str = Field(..., min_length=1, max_length=32)
    target_id: UUID


class NoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    folder: str | None = None
    favorite: bool
    created_at: datetime
    updated_at: datetime
    links: list[dict] = Field(default_factory=list)


class NoteSearchResponse(BaseModel):
    total: int
    results: list[NoteResponse] = Field(default_factory=list)


class NoteTemplate(BaseModel):
    name: str
    title: str
    content: str

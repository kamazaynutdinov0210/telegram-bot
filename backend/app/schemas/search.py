"""Global search schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SearchResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    entity: str  # item | attachment
    id: UUID
    title: str
    snippet: str | None = None
    date: datetime | None = None
    item_id: UUID | None = None
    item_title: str | None = None
    type: str | None = None  # item_type or file extension
    status: str | None = None


class SearchResponse(BaseModel):
    query: str
    total: int
    results: list[SearchResult]
    history: list[str]

"""Collaboration schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.collaboration import InvitationStatus, ItemPermissionLevel, WorkspaceRole


class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    description: str | None = None


class WorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_id: UUID
    name: str
    description: str | None = None
    my_role: WorkspaceRole
    member_count: int = 0


class MemberResponse(BaseModel):
    user_id: UUID
    role: WorkspaceRole
    telegram_id: int | None = None
    username: str | None = None


class InvitationCreate(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=255)
    role: WorkspaceRole = WorkspaceRole.VIEWER


class InvitationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    identifier: str
    role: WorkspaceRole
    token: str
    status: InvitationStatus
    expires_at: datetime | None = None


class AcceptInvitationResponse(BaseModel):
    workspace_id: UUID
    role: WorkspaceRole


class ShareItemRequest(BaseModel):
    item_id: UUID
    permission: ItemPermissionLevel = ItemPermissionLevel.VIEW


class SharedItemResponse(BaseModel):
    item_id: UUID
    title: str
    item_type: str
    due_at: datetime | None = None
    permission: ItemPermissionLevel


class CommentCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_id: UUID
    user_id: UUID
    body: str
    created_at: datetime


class ActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID
    action: str
    target: str | None = None
    created_at: datetime


class WorkspaceDetail(BaseModel):
    workspace: WorkspaceResponse
    members: list[MemberResponse] = Field(default_factory=list)
    invitations: list[InvitationResponse] = Field(default_factory=list)
    items: list[SharedItemResponse] = Field(default_factory=list)
    comments: list[CommentResponse] = Field(default_factory=list)
    activity: list[ActivityResponse] = Field(default_factory=list)

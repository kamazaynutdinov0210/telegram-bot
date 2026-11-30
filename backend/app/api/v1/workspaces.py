"""Collaboration API: workspaces, invitations, sharing, comments."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.collaboration import WorkspaceRole
from app.models.user import User
from app.schemas.collaboration import (
    AcceptInvitationResponse,
    CommentCreate,
    CommentResponse,
    InvitationCreate,
    InvitationResponse,
    MemberResponse,
    SharedItemResponse,
    ShareItemRequest,
    WorkspaceCreate,
    WorkspaceDetail,
    WorkspaceResponse,
)
from app.services.collaboration_service import CollaborationService

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceResponse]:
    return await CollaborationService(db).list_workspaces(current_user)


@router.post("", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(
    body: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceResponse:
    return await CollaborationService(db).create_workspace(current_user, body)


@router.post("/invitations/accept", response_model=AcceptInvitationResponse)
async def accept_invitation(
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AcceptInvitationResponse:
    return await CollaborationService(db).accept(current_user, token)


@router.get("/{workspace_id}", response_model=WorkspaceDetail)
async def get_workspace(
    workspace_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceDetail:
    return await CollaborationService(db).get(current_user, workspace_id)


@router.post("/{workspace_id}/invitations", response_model=InvitationResponse, status_code=201)
async def invite_member(
    workspace_id: UUID,
    body: InvitationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InvitationResponse:
    return await CollaborationService(db).invite(current_user, workspace_id, body)


@router.patch("/{workspace_id}/members/{member_user_id}", response_model=MemberResponse)
async def change_role(
    workspace_id: UUID,
    member_user_id: UUID,
    role: WorkspaceRole,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MemberResponse:
    return await CollaborationService(db).set_role(current_user, workspace_id, member_user_id, role)


@router.post("/{workspace_id}/items", response_model=SharedItemResponse, status_code=201)
async def share_item(
    workspace_id: UUID,
    body: ShareItemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SharedItemResponse:
    return await CollaborationService(db).share_item(current_user, workspace_id, body)


@router.delete("/{workspace_id}/items/{item_id}", status_code=204)
async def unshare_item(
    workspace_id: UUID,
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await CollaborationService(db).unshare_item(current_user, workspace_id, item_id)


@router.post(
    "/{workspace_id}/items/{item_id}/comments",
    response_model=CommentResponse,
    status_code=201,
)
async def add_comment(
    workspace_id: UUID,
    item_id: UUID,
    body: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentResponse:
    return await CollaborationService(db).add_comment(
        current_user, workspace_id, item_id, body.body
    )

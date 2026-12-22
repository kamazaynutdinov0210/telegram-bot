"""Collaboration: additive workspace permissions on top of user ownership.

Ownership is never replaced: sharing an item requires the caller to own it AND
to hold an editor/admin/owner role in the workspace.
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_item import CalendarItem
from app.models.collaboration import (
    ActivityLog,
    Comment,
    Invitation,
    InvitationStatus,
    ItemPermission,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)
from app.models.user import User
from app.schemas.collaboration import (
    AcceptInvitationResponse,
    ActivityResponse,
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

_RANK = {
    WorkspaceRole.VIEWER: 0,
    WorkspaceRole.EDITOR: 1,
    WorkspaceRole.ADMIN: 2,
    WorkspaceRole.OWNER: 3,
}


class CollaborationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def role_for(
        self,
        user: User,
        workspace: Workspace,
        member: WorkspaceMember | None,
    ) -> WorkspaceRole:
        if workspace.owner_id == user.id:
            return WorkspaceRole.OWNER
        if member is None:
            raise HTTPException(status_code=403, detail="Not a member of this workspace.")
        return WorkspaceRole(member.role)

    def require_role(
        self,
        user: User,
        workspace: Workspace,
        member: WorkspaceMember | None,
        minimum: WorkspaceRole,
    ) -> WorkspaceRole:
        role = self.role_for(user, workspace, member)
        if _RANK[role] < _RANK[minimum]:
            raise HTTPException(status_code=403, detail="Insufficient workspace role.")
        return role

    async def _workspace(self, workspace_id: UUID) -> Workspace:
        workspace = (
            await self.db.execute(select(Workspace).where(Workspace.id == workspace_id))
        ).scalar_one_or_none()
        if workspace is None:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        return workspace

    async def _membership(self, user: User, workspace_id: UUID) -> WorkspaceMember | None:
        return (
            await self.db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user.id,
                )
            )
        ).scalar_one_or_none()

    @staticmethod
    def _ws_response(
        workspace: Workspace,
        role: WorkspaceRole,
        member_count: int,
    ) -> WorkspaceResponse:
        return WorkspaceResponse(
            id=workspace.id,
            owner_id=workspace.owner_id,
            name=workspace.name,
            description=workspace.description,
            my_role=role,
            member_count=member_count,
        )

    @staticmethod
    def _as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    def _log(
        self,
        workspace_id: UUID,
        actor_id: UUID,
        action: str,
        target: str | None = None,
    ) -> None:
        self.db.add(
            ActivityLog(
                workspace_id=workspace_id,
                actor_id=actor_id,
                action=action,
                target=target,
                created_at=datetime.now(UTC),
            )
        )

    # -------------------------------------------------------------- workspace
    async def create_workspace(self, user: User, payload: WorkspaceCreate) -> WorkspaceResponse:
        workspace = Workspace(
            owner_id=user.id, name=payload.name, description=payload.description
        )
        self.db.add(workspace)
        await self.db.flush()
        self.db.add(
            WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user.id,
                role=WorkspaceRole.OWNER,
                created_at=datetime.now(UTC),
            )
        )
        await self.db.commit()
        return self._ws_response(workspace, WorkspaceRole.OWNER, 1)

    async def list_workspaces(self, user: User) -> list[WorkspaceResponse]:
        owned = (
            await self.db.execute(select(Workspace).where(Workspace.owner_id == user.id))
        ).scalars().all()
        member_of = (
            await self.db.execute(
                select(Workspace)
                .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
                .where(WorkspaceMember.user_id == user.id)
            )
        ).scalars().all()
        seen: dict[UUID, Workspace] = {w.id: w for w in [*owned, *member_of]}
        result = []
        for workspace in seen.values():
            member = await self._membership(user, workspace.id)
            count = int(
                await self.db.scalar(
                    select(func.count(WorkspaceMember.id)).where(
                        WorkspaceMember.workspace_id == workspace.id
                    )
                ) or 0
            )
            result.append(
                self._ws_response(
                    workspace,
                    self.role_for(user, workspace, member),
                    count,
                )
            )
        return result

    async def get(self, user: User, workspace_id: UUID) -> WorkspaceDetail:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        role = self.role_for(user, workspace, member)

        members = (
            await self.db.execute(
                select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id)
            )
        ).scalars().all()
        member_responses: list[MemberResponse] = []
        for m in members:
            account = await self.db.get(User, m.user_id)
            member_responses.append(
                MemberResponse(
                    user_id=m.user_id,
                    role=WorkspaceRole(m.role),
                    telegram_id=account.telegram_id if account else None,
                    username=account.username if account else None,
                )
            )

        invitations = (
            await self.db.execute(
                select(Invitation).where(
                    Invitation.workspace_id == workspace_id,
                    Invitation.status == InvitationStatus.PENDING,
                )
            )
        ).scalars().all()
        items = (
            await self.db.execute(
                select(ItemPermission, CalendarItem)
                .join(CalendarItem, CalendarItem.id == ItemPermission.item_id)
                .where(ItemPermission.workspace_id == workspace_id)
            )
        ).all()
        comments = (
            await self.db.execute(
                select(Comment).where(Comment.workspace_id == workspace_id)
            )
        ).scalars().all()
        activity = (
            await self.db.execute(
                select(ActivityLog)
                .where(ActivityLog.workspace_id == workspace_id)
                .order_by(ActivityLog.created_at.desc())
                .limit(50)
            )
        ).scalars().all()

        return WorkspaceDetail(
            workspace=self._ws_response(workspace, role, len(members)),
            members=member_responses,
            invitations=[InvitationResponse.model_validate(i) for i in invitations],
            items=[
                SharedItemResponse(
                    item_id=item.id,
                    title=item.title,
                    item_type=item.item_type.value,
                    due_at=item.due_at,
                    permission=permission.permission,
                )
                for permission, item in items
            ],
            comments=[CommentResponse.model_validate(c) for c in comments],
            activity=[ActivityResponse.model_validate(a) for a in activity],
        )

    # ------------------------------------------------------------- invitations
    async def invite(
        self,
        user: User,
        workspace_id: UUID,
        payload: InvitationCreate,
    ) -> InvitationResponse:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        inviter_role = self.require_role(user, workspace, member, WorkspaceRole.ADMIN)
        # Ownership is never granted by invitation, and nobody may invite
        # someone into a role above their own (privilege escalation).
        if payload.role == WorkspaceRole.OWNER or _RANK[payload.role] > _RANK[inviter_role]:
            raise HTTPException(
                status_code=403, detail="Cannot invite a member with that role."
            )
        invite = Invitation(
            workspace_id=workspace.id,
            invited_by=user.id,
            identifier=payload.identifier.strip(),
            role=payload.role,
            token=secrets.token_urlsafe(24),
            status=InvitationStatus.PENDING,
            expires_at=datetime.now(UTC) + timedelta(days=7),
            created_at=datetime.now(UTC),
        )
        self.db.add(invite)
        self._log(workspace.id, user.id, "invite_created", payload.identifier)
        await self.db.commit()
        return InvitationResponse.model_validate(invite)

    async def accept(self, user: User, token: str) -> AcceptInvitationResponse:
        invite = (
            await self.db.execute(select(Invitation).where(Invitation.token == token))
        ).scalar_one_or_none()
        if invite is None or invite.status != InvitationStatus.PENDING:
            raise HTTPException(status_code=404, detail="Invitation not found or already used.")
        if (expires := self._as_utc(invite.expires_at)) and expires < datetime.now(UTC):
            invite.status = InvitationStatus.EXPIRED
            await self.db.commit()
            raise HTTPException(status_code=400, detail="Invitation expired.")
        identifier = invite.identifier.lower()
        if identifier not in {str(user.telegram_id).lower(), (user.username or "").lower()}:
            raise HTTPException(status_code=403, detail="Invitation was issued for another user.")
        existing = await self._membership(user, invite.workspace_id)
        if existing:
            raise HTTPException(status_code=409, detail="Already a member.")
        self.db.add(
            WorkspaceMember(
                workspace_id=invite.workspace_id,
                user_id=user.id,
                role=invite.role,
                created_at=datetime.now(UTC),
            )
        )
        invite.status = InvitationStatus.ACCEPTED
        self._log(invite.workspace_id, user.id, "invite_accepted", None)
        await self.db.commit()
        return AcceptInvitationResponse(
            workspace_id=invite.workspace_id,
            role=WorkspaceRole(invite.role),
        )

    async def set_role(
        self,
        user: User,
        workspace_id: UUID,
        member_user_id: UUID,
        role: WorkspaceRole,
    ) -> MemberResponse:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        self.require_role(user, workspace, member, WorkspaceRole.OWNER)
        if role == WorkspaceRole.OWNER and workspace.owner_id != user.id:
            raise HTTPException(
                status_code=403, detail="Only the workspace owner can grant ownership."
            )
        target = await self._membership_raw(workspace_id, member_user_id)
        if target is None:
            raise HTTPException(status_code=404, detail="Member not found.")
        target.role = role
        self._log(workspace_id, user.id, "role_changed", str(member_user_id))
        await self.db.commit()
        account = await self.db.get(User, member_user_id)
        return MemberResponse(
            user_id=member_user_id,
            role=role,
            telegram_id=account.telegram_id if account else None,
            username=account.username if account else None,
        )

    async def _membership_raw(self, workspace_id: UUID, user_id: UUID) -> WorkspaceMember | None:
        return (
            await self.db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            )
        ).scalar_one_or_none()

    # ------------------------------------------------------------------ items
    async def share_item(
        self,
        user: User,
        workspace_id: UUID,
        payload: ShareItemRequest,
    ) -> SharedItemResponse:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        self.require_role(user, workspace, member, WorkspaceRole.EDITOR)
        item = (
            await self.db.execute(
                select(CalendarItem).where(
                    CalendarItem.id == payload.item_id,
                    CalendarItem.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail="Owned item not found.")
        existing = (
            await self.db.execute(
                select(ItemPermission).where(
                    ItemPermission.workspace_id == workspace_id,
                    ItemPermission.item_id == item.id,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.permission = payload.permission
            permission = existing
        else:
            permission = ItemPermission(
                workspace_id=workspace_id,
                item_id=item.id,
                permission=payload.permission,
                created_at=datetime.now(UTC),
            )
            self.db.add(permission)
        self._log(workspace_id, user.id, "item_shared", item.title)
        await self.db.commit()
        return SharedItemResponse(
            item_id=item.id,
            title=item.title,
            item_type=item.item_type.value,
            due_at=item.due_at,
            permission=permission.permission,
        )

    async def unshare_item(self, user: User, workspace_id: UUID, item_id: UUID) -> None:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        self.require_role(user, workspace, member, WorkspaceRole.EDITOR)
        permission = (
            await self.db.execute(
                select(ItemPermission).where(
                    ItemPermission.workspace_id == workspace_id,
                    ItemPermission.item_id == item_id,
                )
            )
        ).scalar_one_or_none()
        if permission is None:
            raise HTTPException(status_code=404, detail="Shared item not found.")
        await self.db.delete(permission)
        self._log(workspace_id, user.id, "item_unshared", str(item_id))
        await self.db.commit()

    # ---------------------------------------------------------------- comments
    async def add_comment(
        self,
        user: User,
        workspace_id: UUID,
        item_id: UUID,
        body: str,
    ) -> CommentResponse:
        workspace = await self._workspace(workspace_id)
        member = await self._membership(user, workspace_id)
        self.role_for(user, workspace, member)
        permission = (
            await self.db.execute(
                select(ItemPermission).where(
                    ItemPermission.workspace_id == workspace_id,
                    ItemPermission.item_id == item_id,
                )
            )
        ).scalar_one_or_none()
        if permission is None:
            raise HTTPException(status_code=404, detail="Item is not shared in this workspace.")
        comment = Comment(
            workspace_id=workspace_id,
            item_id=item_id,
            user_id=user.id,
            body=body.strip(),
            created_at=datetime.now(UTC),
        )
        self.db.add(comment)
        self._log(workspace_id, user.id, "comment_added", str(item_id))
        await self.db.commit()
        return CommentResponse.model_validate(comment)


__all__ = ["CollaborationService"]

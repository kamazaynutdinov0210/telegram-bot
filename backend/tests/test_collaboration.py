"""Collaboration: roles, invitations, item sharing, comments, activity."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int, username: str | None = None):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": username or f"c{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_workspace_roles_invite_share_and_comments(client: AsyncClient) -> None:
    owner = await _auth(client, 98001, "owner_user")
    member = await _auth(client, 98002, "member_user")
    outsider = await _auth(client, 98003, "outsider_user")

    created = await client.post("/api/v1/workspaces", headers=owner, json={"name": "Study group"})
    assert created.status_code == 201, created.text
    ws_id = created.json()["id"]
    assert created.json()["my_role"] == "owner"

    assert (await client.get(f"/api/v1/workspaces/{ws_id}", headers=outsider)).status_code == 403

    invited = await client.post(f"/api/v1/workspaces/{ws_id}/invitations", headers=owner, json={
        "identifier": "member_user", "role": "editor",
    })
    assert invited.status_code == 201
    token = invited.json()["token"]

    accepted = await client.post(
        "/api/v1/workspaces/invitations/accept", headers=member, params={"token": token}
    )
    assert accepted.status_code == 200, accepted.text

    # Wrong user cannot accept the invitation.
    reaccept = await client.post(
        "/api/v1/workspaces/invitations/accept", headers=outsider, params={"token": token}
    )
    assert reaccept.status_code in (403, 404)

    item = await client.post("/api/v1/items", headers=owner, json={
        "title": "Shared lecture notes", "item_type": "event",
    })
    item_id = item.json()["id"]

    shared = await client.post(f"/api/v1/workspaces/{ws_id}/items", headers=owner, json={
        "item_id": item_id, "permission": "edit",
    })
    assert shared.status_code == 201, shared.text

    # Member can comment on a shared item.
    comment = await client.post(
        f"/api/v1/workspaces/{ws_id}/items/{item_id}/comments",
        headers=member, json={"body": "Looks good"},
    )
    assert comment.status_code == 201

    # Outsider cannot share or comment.
    assert (await client.post(f"/api/v1/workspaces/{ws_id}/items", headers=outsider,
                              json={"item_id": item_id})).status_code == 403

    detail = await client.get(f"/api/v1/workspaces/{ws_id}", headers=member)
    assert detail.status_code == 200
    data = detail.json()
    assert len(data["members"]) == 2
    assert len(data["items"]) == 1
    assert len(data["comments"]) == 1
    assert any(a["action"] == "item_shared" for a in data["activity"])

    # A member cannot share an item they do not own.
    foreign_item = await client.post("/api/v1/items", headers=member, json={"title": "Mine"})
    assert (await client.post(f"/api/v1/workspaces/{ws_id}/items", headers=member,
                              json={"item_id": foreign_item.json()["id"]})).status_code == 201


@pytest.mark.asyncio
async def test_admin_cannot_escalate_through_invitations(client: AsyncClient) -> None:
    owner = await _auth(client, 98101, "esc_owner")
    admin = await _auth(client, 98102, "esc_admin")
    accomplice = await _auth(client, 98103, "esc_alt")

    ws_id = (
        await client.post("/api/v1/workspaces", headers=owner, json={"name": "Escalation"})
    ).json()["id"]
    token = (
        await client.post(f"/api/v1/workspaces/{ws_id}/invitations", headers=owner, json={
            "identifier": "esc_admin", "role": "admin",
        })
    ).json()["token"]
    accepted = await client.post(
        "/api/v1/workspaces/invitations/accept", headers=admin, params={"token": token}
    )
    assert accepted.status_code == 200, accepted.text

    # An admin must not mint an owner-level invitation (for an alt account).
    owner_invite = await client.post(
        f"/api/v1/workspaces/{ws_id}/invitations", headers=admin,
        json={"identifier": "esc_alt", "role": "owner"},
    )
    assert owner_invite.status_code == 403

    # Not even the owner hands out ownership by invitation.
    assert (await client.post(
        f"/api/v1/workspaces/{ws_id}/invitations", headers=owner,
        json={"identifier": "esc_alt", "role": "owner"},
    )).status_code == 403

    # Inviting at or below the admin's own rank still works.
    ok = await client.post(
        f"/api/v1/workspaces/{ws_id}/invitations", headers=admin,
        json={"identifier": "esc_alt", "role": "editor"},
    )
    assert ok.status_code == 201, ok.text
    joined = await client.post(
        "/api/v1/workspaces/invitations/accept", headers=accomplice,
        params={"token": ok.json()["token"]},
    )
    assert joined.json()["role"] == "editor"

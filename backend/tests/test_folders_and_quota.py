from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from tests.conftest import build_signed_init_data


async def _auth_headers(client: AsyncClient, telegram_id: int, username: str) -> tuple[dict, UUID]:
    init_data = build_signed_init_data({"id": telegram_id, "username": username})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init_data})
    assert resp.status_code == 200
    payload = resp.json()
    return (
        {"Authorization": f"Bearer {payload['access_token']}"},
        UUID(payload["user"]["id"]),
    )


async def _create_item(client: AsyncClient, headers: dict, title: str = "Files item") -> str:
    resp = await client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": title,
            "item_type": "assignment",
            "due_at": "2026-12-05T23:59:00Z",
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def _upload(
    client: AsyncClient,
    headers: dict,
    item_id: str,
    name: str,
    content: bytes,
) -> dict:
    resp = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": (name, content, "text/plain")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_folder(
    client: AsyncClient,
    headers: dict,
    name: str,
    parent_id: str | None = None,
) -> dict:
    resp = await client.post(
        "/api/v1/folders",
        headers=headers,
        json={"name": name, "parent_id": parent_id},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_folder_create_list_rename_move_and_cycle_guard(client: AsyncClient) -> None:
    headers, _ = await _auth_headers(client, 710, "folder_owner")

    root = await _create_folder(client, headers, "Lectures")
    child = await _create_folder(client, headers, "  Week 1  ", root["id"])
    grandchild = await _create_folder(client, headers, "Slides", child["id"])
    assert root["name"] == "Lectures"
    assert child["name"] == "Week 1"
    assert child["parent_id"] == root["id"]

    folders = await client.get("/api/v1/folders", headers=headers)
    assert folders.status_code == 200
    by_id = {item["id"]: item for item in folders.json()}
    assert len(by_id) == 3
    assert by_id[root["id"]]["child_count"] == 1
    assert by_id[child["id"]]["child_count"] == 1
    assert by_id[grandchild["id"]]["attachment_count"] == 0

    renamed = await client.patch(
        f"/api/v1/folders/{child['id']}",
        headers=headers,
        json={"name": " Week One "},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Week One"

    self_parent = await client.patch(
        f"/api/v1/folders/{root['id']}",
        headers=headers,
        json={"parent_id": root["id"]},
    )
    assert self_parent.status_code == 400

    cycle = await client.patch(
        f"/api/v1/folders/{root['id']}",
        headers=headers,
        json={"parent_id": grandchild["id"]},
    )
    assert cycle.status_code == 400
    assert "descendant" in cycle.json()["detail"]

    moved = await client.patch(
        f"/api/v1/folders/{child['id']}",
        headers=headers,
        json={"parent_id": None},
    )
    assert moved.status_code == 200
    assert moved.json()["parent_id"] is None

    invalid = await client.post(
        "/api/v1/folders",
        headers=headers,
        json={"name": "bad/name"},
    )
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_attachment_folder_move_and_safe_delete(client: AsyncClient) -> None:
    headers, _ = await _auth_headers(client, 711, "mover")
    item_id = await _create_item(client, headers)
    folder = await _create_folder(client, headers, "Papers")
    attachment = await _upload(client, headers, item_id, "notes.txt", b"hello notes")

    moved = await client.patch(
        f"/api/v1/attachments/{attachment['id']}/folder",
        headers=headers,
        json={"folder_id": folder["id"]},
    )
    assert moved.status_code == 200
    assert moved.json()["folder_id"] == folder["id"]
    assert "storage_key" not in moved.json()

    folders = await client.get("/api/v1/folders", headers=headers)
    assert folders.json()[0]["attachment_count"] == 1

    blocked_by_files = await client.delete(f"/api/v1/folders/{folder['id']}", headers=headers)
    assert blocked_by_files.status_code == 409
    assert "files" in blocked_by_files.json()["detail"]

    root_move = await client.patch(
        f"/api/v1/attachments/{attachment['id']}/folder",
        headers=headers,
        json={"folder_id": None},
    )
    assert root_move.status_code == 200
    assert root_move.json()["folder_id"] is None

    child = await _create_folder(client, headers, "Drafts", folder["id"])
    blocked_by_child = await client.delete(f"/api/v1/folders/{folder['id']}", headers=headers)
    assert blocked_by_child.status_code == 409
    assert "subfolders" in blocked_by_child.json()["detail"]

    child_delete = await client.delete(f"/api/v1/folders/{child['id']}", headers=headers)
    assert child_delete.status_code == 204
    folder_delete = await client.delete(f"/api/v1/folders/{folder['id']}", headers=headers)
    assert folder_delete.status_code == 204
    assert (await client.get("/api/v1/folders", headers=headers)).json() == []


@pytest.mark.asyncio
async def test_cross_user_folder_and_attachment_access_is_denied(client: AsyncClient) -> None:
    headers_a, _ = await _auth_headers(client, 712, "alice")
    headers_b, _ = await _auth_headers(client, 713, "mallory")

    folder_a = await _create_folder(client, headers_a, "Private A")
    folder_b = await _create_folder(client, headers_b, "Private B")
    item_a = await _create_item(client, headers_a)
    attachment_a = await _upload(client, headers_a, item_a, "secret.txt", b"alice data")

    listed_b = await client.get("/api/v1/folders", headers=headers_b)
    assert [item["id"] for item in listed_b.json()] == [folder_b["id"]]

    assert (
        await client.patch(
            f"/api/v1/folders/{folder_a['id']}",
            headers=headers_b,
            json={"name": "pwned"},
        )
    ).status_code == 404
    denied_delete = await client.delete(f"/api/v1/folders/{folder_a['id']}", headers=headers_b)
    assert denied_delete.status_code == 404
    assert (
        await client.post(
            "/api/v1/folders",
            headers=headers_b,
            json={"name": "child", "parent_id": folder_a["id"]},
        )
    ).status_code == 404

    assert (
        await client.patch(
            f"/api/v1/attachments/{attachment_a['id']}/folder",
            headers=headers_b,
            json={"folder_id": folder_b["id"]},
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/attachments/{attachment_a['id']}/folder",
            headers=headers_a,
            json={"folder_id": folder_b["id"]},
        )
    ).status_code == 404

    usage_b = await client.get("/api/v1/storage/usage", headers=headers_b)
    assert usage_b.status_code == 200
    assert usage_b.json()["used_bytes"] == 0
    assert usage_b.json()["file_count"] == 0

    usage_a = await client.get("/api/v1/storage/usage", headers=headers_a)
    assert usage_a.json()["used_bytes"] == len(b"alice data")
    assert usage_a.json()["file_count"] == 1


@pytest.mark.asyncio
async def test_duplicate_sibling_names_are_rejected_case_insensitively(
    client: AsyncClient,
) -> None:
    headers, _ = await _auth_headers(client, 714, "names")

    root = await _create_folder(client, headers, "Reports")
    duplicate = await client.post(
        "/api/v1/folders",
        headers=headers,
        json={"name": " reports "},
    )
    assert duplicate.status_code == 409

    child = await _create_folder(client, headers, "Reports", root["id"])
    assert child["parent_id"] == root["id"]
    duplicate_child = await client.post(
        "/api/v1/folders",
        headers=headers,
        json={"name": "REPORTS", "parent_id": root["id"]},
    )
    assert duplicate_child.status_code == 409

    conflicting_move = await client.patch(
        f"/api/v1/folders/{child['id']}",
        headers=headers,
        json={"name": "reports", "parent_id": None},
    )
    assert conflicting_move.status_code == 409

    unchanged = await client.patch(
        f"/api/v1/folders/{root['id']}",
        headers=headers,
        json={"name": "Reports"},
    )
    assert unchanged.status_code == 200


@pytest.mark.asyncio
async def test_quota_enforced_before_saving_bytes_with_user_override(
    client: AsyncClient,
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    test_settings.STORAGE_QUOTA_MB = 1  # 1,048,576 bytes
    headers, user_id = await _auth_headers(client, 715, "quota_user")
    item_id = await _create_item(client, headers)

    first = await _upload(client, headers, item_id, "first.txt", b"A" * 700_000)
    assert first["size_bytes"] == 700_000

    rejected = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("second.txt", b"B" * 400_000, "text/plain")},
    )
    assert rejected.status_code == 413
    assert "quota" in rejected.json()["detail"].lower()

    usage = await client.get("/api/v1/storage/usage", headers=headers)
    assert usage.json()["used_bytes"] == 700_000
    assert usage.json()["file_count"] == 1

    user = (await db_session.execute(select(User).where(User.id == user_id))).scalar_one()
    user.storage_quota_bytes = 750_000
    await db_session.commit()
    overridden = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("small.txt", b"C" * 100_000, "text/plain")},
    )
    assert overridden.status_code == 413
    assert "750000" in overridden.json()["detail"]

    user.storage_quota_bytes = None
    await db_session.commit()
    allowed = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("small.txt", b"C" * 100_000, "text/plain")},
    )
    assert allowed.status_code == 201


@pytest.mark.asyncio
async def test_storage_usage_reports_real_active_bytes_and_breakdown(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    headers, _ = await _auth_headers(client, 716, "usage")
    item_id = await _create_item(client, headers)

    await _upload(client, headers, item_id, "one.txt", b"0123456789")
    await _upload(client, headers, item_id, "two.md", b"a" * 20)
    doomed = await _upload(client, headers, item_id, "three.txt", b"xyz")

    usage = await client.get("/api/v1/storage/usage", headers=headers)
    data = usage.json()
    assert usage.status_code == 200
    assert data["used_bytes"] == 10 + 20 + 3
    assert data["file_count"] == 3
    assert data["quota_bytes"] == test_settings.storage_quota_bytes
    assert data["free_bytes"] == data["quota_bytes"] - data["used_bytes"]
    assert data["by_extension"] == [
        {"extension": "md", "file_count": 1, "used_bytes": 20},
        {"extension": "txt", "file_count": 2, "used_bytes": 13},
    ]

    assert (
        await client.delete(f"/api/v1/attachments/{doomed['id']}", headers=headers)
    ).status_code == 204

    after_delete = (await client.get("/api/v1/storage/usage", headers=headers)).json()
    assert after_delete["used_bytes"] == 30
    assert after_delete["file_count"] == 2
    assert after_delete["by_extension"] == [
        {"extension": "md", "file_count": 1, "used_bytes": 20},
        {"extension": "txt", "file_count": 1, "used_bytes": 10},
    ]

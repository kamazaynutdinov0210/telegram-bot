"""Tests for the Assignment Workspace API (ownership, checklist, file purposes)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import build_signed_init_data

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
TXT = b"Instructions: answer all questions"


async def _auth(client: AsyncClient, telegram_id: int, username: str):
    init_data = build_signed_init_data({"id": telegram_id, "username": username})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init_data})
    assert resp.status_code == 200
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}


async def _item(client: AsyncClient, headers: dict, **extra) -> str:
    body = {
        "title": "CS301 Assignment 3",
        "item_type": "assignment",
        "due_at": "2026-12-10T23:59:00Z",
        **extra,
    }
    resp = await client.post("/api/v1/items", headers=headers, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_workspace_groups_files_and_tracks_checklist(client: AsyncClient) -> None:
    alice = await _auth(client, 81001, "alice_ws")
    item_id = await _item(
        client,
        alice,
        course_name="CS301",
        notes="Start with question 1",
        submission_link="https://example.com/submit",
        release_at="2026-12-01T00:00:00Z",
        checklist=[{"id": "s1", "text": "Read prompt", "done": True},
                   {"id": "s2", "text": "Write draft", "done": False}],
    )

    for fname, purpose in [("prompt.pdf", "instructions"), ("notes.txt", "reference")]:
        resp = await client.post(
            f"/api/v1/items/{item_id}/attachments",
            headers=alice,
            files={"file": (fname, PDF if fname.endswith("pdf") else TXT)},
            data={"purpose": purpose},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["purpose"] == purpose

    ws = await client.get(f"/api/v1/items/{item_id}/workspace", headers=alice)
    assert ws.status_code == 200
    data = ws.json()
    assert data["course_name"] == "CS301"
    assert data["notes"] == "Start with question 1"
    assert data["submission_link"] == "https://example.com/submit"
    assert data["progress"] == {"total": 2, "done": 1, "percent": 50}
    by_purpose = {g["purpose"]: g["attachments"] for g in data["files_by_purpose"]}
    assert by_purpose["instructions"][0]["display_name"] == "prompt.pdf"
    assert by_purpose["reference"][0]["display_name"] == "notes.txt"


@pytest.mark.asyncio
async def test_checklist_and_purpose_require_ownership(client: AsyncClient) -> None:
    alice = await _auth(client, 81002, "alice_own")
    bob = await _auth(client, 81003, "bob_own")
    item_id = await _item(client, alice)

    added = await client.post(
        f"/api/v1/items/{item_id}/checklist",
        headers=alice,
        json={"text": "Submit via portal"},
    )
    assert added.status_code == 200
    step_id = added.json()["checklist"][0]["id"]

    assert (await client.get(f"/api/v1/items/{item_id}/workspace", headers=bob)).status_code == 404
    assert (
        await client.patch(f"/api/v1/items/{item_id}/checklist/{step_id}", headers=bob)
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/items/{item_id}/checklist/{step_id}", headers=bob)
    ).status_code == 404

    toggled = await client.patch(
        f"/api/v1/items/{item_id}/checklist/{step_id}", headers=alice
    )
    assert toggled.json()["checklist"][0]["done"] is True
    removed = await client.delete(
        f"/api/v1/items/{item_id}/checklist/{step_id}", headers=alice
    )
    assert removed.json()["checklist"] == []


@pytest.mark.asyncio
async def test_attachment_purpose_update_and_missing_step(client: AsyncClient) -> None:
    headers = await _auth(client, 81004, "purpose_user")
    item_id = await _item(client, headers)
    up = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("draft.pdf", PDF)},
    )
    assert up.status_code == 201
    att_id = up.json()["id"]

    changed = await client.patch(
        f"/api/v1/attachments/{att_id}/purpose",
        headers=headers,
        json={"purpose": "final"},
    )
    assert changed.status_code == 200
    assert changed.json()["purpose"] == "final"

    missing = await client.patch(
        f"/api/v1/items/{item_id}/checklist/does-not-exist", headers=headers
    )
    assert missing.status_code == 404

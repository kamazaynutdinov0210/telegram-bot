"""Backup export, signed download, preview, and verified restore."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"b{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_export_download_preview_and_restore(client: AsyncClient) -> None:
    alice = await _auth(client, 89001)
    bob = await _auth(client, 89002)

    item = await client.post("/api/v1/items", headers=alice, json={
        "title": "Portable assignment",
        "item_type": "assignment",
        "due_at": "2026-12-20T23:59:00Z",
        "notes": "Restore me",
    })
    assert item.status_code == 201
    item_id = item.json()["id"]

    up = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=alice,
        files={"file": ("notes.pdf", PDF, "application/pdf")},
    )
    assert up.status_code == 201

    exported = await client.post("/api/v1/backup/export", headers=alice)
    assert exported.status_code == 201, exported.text
    backup = exported.json()
    assert backup["details"]["items"] >= 1
    assert backup["details"]["attachments"] >= 1
    assert "storage_key" not in backup

    downloaded = await client.get(backup["download_url"])
    assert downloaded.status_code == 200
    archive = downloaded.content
    assert archive[:2] == b"PK"

    preview = await client.post(
        "/api/v1/backup/restore/preview",
        headers=bob,
        files={"file": ("backup.zip", archive, "application/zip")},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["items"] >= 1
    assert preview.json()["conflicts"] == 0

    no_confirm = await client.post(
        "/api/v1/backup/restore/apply",
        headers=bob,
        files={"file": ("backup.zip", archive, "application/zip")},
        data={"strategy": "skip", "confirm": "false"},
    )
    assert no_confirm.status_code == 400

    applied = await client.post(
        "/api/v1/backup/restore/apply",
        headers=bob,
        files={"file": ("backup.zip", archive, "application/zip")},
        data={"strategy": "skip", "confirm": "true"},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["attachments"] >= 1

    restored = await client.get("/api/v1/items", headers=bob)
    assert any(
        i["title"] == "Portable assignment" and i["notes"] == "Restore me"
        for i in restored.json()
    )

    # Bob cannot access Alice's backup.
    foreign = await client.get(f"/api/v1/backup/{backup['id']}/download", headers=bob)
    assert foreign.status_code == 404


@pytest.mark.asyncio
async def test_restore_requires_valid_archive(client: AsyncClient) -> None:
    headers = await _auth(client, 89003)
    preview = await client.post(
        "/api/v1/backup/restore/preview",
        headers=headers,
        files={"file": ("bad.zip", b"not a zip", "application/zip")},
    )
    assert preview.status_code == 400

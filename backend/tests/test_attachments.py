from pathlib import Path
from uuid import UUID

import pytest
from httpx import AsyncClient

from app.core.config import Settings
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


async def _create_item(client: AsyncClient, headers: dict, title: str = "CS401 Project") -> str:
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


@pytest.mark.asyncio
async def test_upload_preview_download_rename_and_delete_attachment(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    headers, user_id = await _auth_headers(client, 701, "eve")
    item_id = await _create_item(client, headers)

    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    up_resp = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("syllabus.pdf", pdf_bytes, "application/pdf")},
        data={"display_name": "CS401 Syllabus"},
    )
    assert up_resp.status_code == 201
    att = up_resp.json()
    assert att["display_name"] == "CS401 Syllabus.pdf"
    assert att["mime_type"] == "application/pdf"
    assert att["previewable"] is True
    assert "storage_key" not in att

    # Confirm private file exists on disk under user folder
    user_dir = Path(test_settings.FILE_STORAGE_ROOT) / str(user_id)
    stored_files = list(user_dir.glob("*.bin"))
    assert len(stored_files) == 1

    # Preview via signed token without Authorization header (simulating browser/Mini App img/pdf)
    preview_resp = await client.get(att["preview_url"])
    assert preview_resp.status_code == 200
    assert preview_resp.content == pdf_bytes
    assert preview_resp.headers["x-content-type-options"] == "nosniff"
    assert "inline;" in preview_resp.headers["content-disposition"]

    # Download via signed token
    dl_resp = await client.get(att["download_url"])
    assert dl_resp.status_code == 200
    assert "attachment;" in dl_resp.headers["content-disposition"]

    # Rename attachment (with path traversal characters stripped)
    ren_resp = await client.patch(
        f"/api/v1/attachments/{att['id']}",
        headers=headers,
        json={"display_name": "../../Final Syllabus"},
    )
    assert ren_resp.status_code == 200
    assert ".." not in ren_resp.json()["display_name"]
    assert ren_resp.json()["display_name"].endswith(".pdf")

    # Delete attachment -> removes file from disk and hides from list
    del_resp = await client.delete(f"/api/v1/attachments/{att['id']}", headers=headers)
    assert del_resp.status_code == 204
    assert list(user_dir.glob("*.bin")) == []
    assert (await client.get(att["download_url"])).status_code == 404


@pytest.mark.asyncio
async def test_attachment_validation_rejects_bad_types_spoofed_magic_and_limits(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    headers, _ = await _auth_headers(client, 702, "frank")
    item_id = await _create_item(client, headers)

    # Disallowed extension
    r_exe = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert r_exe.status_code == 400

    # Spoofed PDF (MZ executable renamed to .pdf)
    r_spoof = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("fake.pdf", b"MZ\x90\x00executable", "application/pdf")},
    )
    assert r_spoof.status_code == 400
    assert "PDF signature" in r_spoof.json()["detail"]

    # Valid DOCX (PK ZIP container) & valid PNG & valid TXT
    for fname, data, ctype in [
        ("notes.docx", b"PK\x03\x04dummy-docx-content", "application/octet-stream"),
        ("diagram.png", b"\x89PNG\r\n\x1a\npngdata", "image/png"),
        ("readme.txt", b"Assignment instructions", "text/plain"),
    ]:
        ok = await client.post(
            f"/api/v1/items/{item_id}/attachments",
            headers=headers,
            files={"file": (fname, data, ctype)},
        )
        assert ok.status_code == 201

    # Enforce per-item file limit
    test_settings.MAX_FILES_PER_ITEM = 3
    r_limit = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers,
        files={"file": ("extra.txt", b"too many", "text/plain")},
    )
    assert r_limit.status_code == 400
    assert "Maximum" in r_limit.json()["detail"]


@pytest.mark.asyncio
async def test_attachment_ownership_and_item_deletion_cleanup(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    headers_a, user_a = await _auth_headers(client, 703, "grace")
    headers_b, _ = await _auth_headers(client, 704, "mallory")

    item_id = await _create_item(client, headers_a)
    up = await client.post(
        f"/api/v1/items/{item_id}/attachments",
        headers=headers_a,
        files={"file": ("notes.txt", b"private academic notes", "text/plain")},
    )
    assert up.status_code == 201
    att = up.json()

    # Mallory cannot upload, list, rename, download, or delete Grace's attachment
    assert (
        await client.post(
            f"/api/v1/items/{item_id}/attachments",
            headers=headers_b,
            files={"file": ("x.txt", b"x", "text/plain")},
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/items/{item_id}/attachments", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/attachments/{att['id']}",
            headers=headers_b,
            json={"display_name": "pwned.txt"},
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/attachments/{att['id']}/download", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/attachments/{att['id']}/download?token=tampered")
    ).status_code == 401
    assert (
        await client.delete(f"/api/v1/attachments/{att['id']}", headers=headers_b)
    ).status_code == 404

    # Deleting the parent item cleans up physical files on disk
    user_dir = Path(test_settings.FILE_STORAGE_ROOT) / str(user_a)
    assert len(list(user_dir.glob("*.bin"))) == 1
    assert (await client.delete(f"/api/v1/items/{item_id}", headers=headers_a)).status_code == 204
    assert list(user_dir.glob("*.bin")) == []

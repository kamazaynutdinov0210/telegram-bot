"""Backup export, signed download, preview, and verified restore."""

from __future__ import annotations

import io
import json
import uuid
import zipfile

import pytest
from fastapi import HTTPException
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


def _manifest(**overrides) -> dict:
    manifest = {
        "format": "chronomate-backup",
        "version": 1,
        "exported_at": "2026-01-01T00:00:00+00:00",
        "user": {},
        "items": [],
        "reminders": [],
        "focus_sessions": [],
    }
    manifest.update(overrides)
    return manifest


def _archive(entries: list[tuple[str | object, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in entries:
            archive.writestr(name, payload)
    return buffer.getvalue()


def _service(db_session, settings):
    from app.services.backup_service import BackupService

    return BackupService(db_session, settings)


def test_parse_rejects_path_traversal(db_session, test_settings) -> None:
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("../evil.bin", b"x"),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


def test_parse_rejects_absolute_path(db_session, test_settings) -> None:
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("/etc/passwd", b"x"),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


def test_parse_rejects_unexpected_entry(db_session, test_settings) -> None:
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("notes.txt", b"x"),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


def test_parse_rejects_directory_entry(db_session, test_settings) -> None:
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("attachments/", b""),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


def test_parse_rejects_symlink_entry(db_session, test_settings) -> None:
    info = zipfile.ZipInfo("attachments/link.bin")
    info.external_attr = 0o120777 << 16
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            (info, b"target"),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_parse_rejects_duplicate_entries(db_session, test_settings) -> None:
    manifest = json.dumps(_manifest()).encode()
    content = _archive([("manifest.json", manifest), ("manifest.json", manifest)])
    with pytest.raises(HTTPException) as exc:
        _service(db_session, test_settings)._parse_archive(content)
    assert exc.value.status_code == 400


def test_parse_rejects_too_many_entries(db_session, test_settings) -> None:
    settings = test_settings.model_copy(update={"MAX_BACKUP_ENTRIES": 2})
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("attachments/a.bin", b"a"),
            ("attachments/b.bin", b"b"),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, settings)._parse_archive(content)
    assert exc.value.status_code == 413


def test_parse_rejects_oversized_archive(db_session, test_settings) -> None:
    settings = test_settings.model_copy(update={"MAX_BACKUP_SIZE_MB": 1})
    content = _archive([("manifest.json", json.dumps(_manifest()).encode())])
    content += b"x" * (1024 * 1024)
    with pytest.raises(HTTPException) as exc:
        _service(db_session, settings)._parse_archive(content)
    assert exc.value.status_code == 413


def test_parse_rejects_uncompressed_bomb(db_session, test_settings) -> None:
    settings = test_settings.model_copy(
        update={
            "MAX_BACKUP_SIZE_MB": 10,
            "MAX_BACKUP_UNCOMPRESSED_MB": 1,
            "MAX_BACKUP_COMPRESSION_RATIO": 10_000,
        }
    )
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("attachments/bomb.bin", b"\x00" * (2 * 1024 * 1024)),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, settings)._parse_archive(content)
    assert exc.value.status_code == 413


def test_parse_rejects_high_compression_ratio(db_session, test_settings) -> None:
    settings = test_settings.model_copy(
        update={
            "MAX_BACKUP_SIZE_MB": 10,
            "MAX_BACKUP_UNCOMPRESSED_MB": 10,
            "MAX_BACKUP_COMPRESSION_RATIO": 5,
        }
    )
    content = _archive(
        [
            ("manifest.json", json.dumps(_manifest()).encode()),
            ("attachments/bomb.bin", b"\x00" * (1024 * 1024)),
        ]
    )
    with pytest.raises(HTTPException) as exc:
        _service(db_session, settings)._parse_archive(content)
    assert exc.value.status_code == 413


@pytest.mark.asyncio
async def test_restore_rejects_attachment_checksum_mismatch(client: AsyncClient) -> None:
    headers = await _auth(client, 89004)
    item_id = str(uuid.uuid4())
    manifest = _manifest(
        items=[
            {
                "id": item_id,
                "title": "Tampered",
                "attachments": [
                    {
                        "id": str(uuid.uuid4()),
                        "display_name": "notes.pdf",
                        "original_filename": "notes.pdf",
                        "mime_type": "application/pdf",
                        "file_extension": "pdf",
                        "size_bytes": len(PDF),
                        "sha256_checksum": "0" * 64,
                        "purpose": "reference",
                        "file": "attachments/tampered.bin",
                    }
                ],
            }
        ]
    )
    content = _archive(
        [
            ("manifest.json", json.dumps(manifest).encode()),
            ("attachments/tampered.bin", PDF),
        ]
    )
    response = await client.post(
        "/api/v1/backup/restore/apply",
        headers=headers,
        files={"file": ("backup.zip", content, "application/zip")},
        data={"strategy": "skip", "confirm": "true"},
    )
    assert response.status_code == 400
    assert "checksum" in response.json()["detail"].lower()



@pytest.mark.asyncio
async def test_restore_ignores_declared_mime_and_foreign_focus_item(
    client: AsyncClient, db_session
) -> None:
    victim = await _auth(client, 89006)
    victim_item = (
        await client.post("/api/v1/items", headers=victim, json={"title": "Private"})
    ).json()["id"]

    headers = await _auth(client, 89007)
    item_id = str(uuid.uuid4())
    manifest = _manifest(
        items=[
            {
                "id": item_id,
                "title": "Crafted",
                "attachments": [
                    {
                        "id": str(uuid.uuid4()),
                        "display_name": "notes.pdf",
                        "original_filename": "notes.pdf",
                        "mime_type": "text/html",
                        "file_extension": "pdf",
                        "size_bytes": len(PDF),
                        "purpose": "reference",
                        "file": "attachments/notes.bin",
                    }
                ],
            }
        ],
        focus_sessions=[
            {
                "id": str(uuid.uuid4()),
                "item_id": victim_item,
                "status": "completed",
                "planned_minutes": 25,
            }
        ],
    )
    content = _archive(
        [("manifest.json", json.dumps(manifest).encode()), ("attachments/notes.bin", PDF)]
    )
    response = await client.post(
        "/api/v1/backup/restore/apply",
        headers=headers,
        files={"file": ("backup.zip", content, "application/zip")},
        data={"strategy": "skip", "confirm": "true"},
    )
    assert response.status_code == 200, response.text

    files = (await client.get("/api/v1/attachments", headers=headers)).json()
    assert [f["mime_type"] for f in files] == ["application/pdf"]

    from sqlalchemy import select

    from app.models.focus_session import FocusSession

    item_ids = (await db_session.execute(select(FocusSession.item_id))).scalars().all()
    assert item_ids, "focus session should have been restored"
    assert uuid.UUID(victim_item) not in set(item_ids)

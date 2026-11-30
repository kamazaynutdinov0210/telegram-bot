"""Knowledge vault: ownership, search, links/backlinks, markdown export."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"n{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_notes_lifecycle_search_links_and_backlinks(client: AsyncClient) -> None:
    alice = await _auth(client, 96001)
    bob = await _auth(client, 96002)

    created = await client.post("/api/v1/notes", headers=alice, json={
        "title": "Networking revision",
        "content": "OSI model layers and TCP handshake",
        "tags": ["networks", "exam"],
        "folder": "CS301",
        "favorite": True,
    })
    assert created.status_code == 201
    note_id = created.json()["id"]

    assert (await client.get(f"/api/v1/notes/{note_id}", headers=bob)).status_code == 404
    assert (await client.get("/api/v1/notes", headers=bob)).json() == []

    found = await client.get("/api/v1/notes/search", headers=alice, params={"q": "handshake"})
    assert found.json()["total"] == 1
    tagged = await client.get("/api/v1/notes/search", headers=alice,
                              params={"q": "network", "tag": "exam"})
    assert tagged.json()["total"] == 1

    target = "550e8400-e29b-41d4-a716-446655440000"
    linked = await client.post(f"/api/v1/notes/{note_id}/links", headers=alice, json={
        "target_type": "assignment", "target_id": target,
    })
    assert linked.status_code == 200
    assert len(linked.json()["links"]) == 1

    backlinks = await client.get(f"/api/v1/notes/backlinks/assignment/{target}", headers=alice)
    assert len(backlinks.json()) == 1
    assert backlinks.json()[0]["id"] == note_id

    exported = await client.get(f"/api/v1/notes/{note_id}/export", headers=alice)
    assert exported.status_code == 200
    assert "# Networking revision" in exported.text
    assert "Tags: networks, exam" in exported.text

    assert (await client.get("/api/v1/notes/templates")).status_code == 200

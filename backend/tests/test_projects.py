"""Projects: ownership, milestones, dependencies and cycle prevention."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"p{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_project_milestones_and_dependency_cycles(client: AsyncClient) -> None:
    alice = await _auth(client, 94001)
    bob = await _auth(client, 94002)

    project = await client.post("/api/v1/projects", headers=alice, json={"title": "Portfolio"})
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    assert (await client.get(f"/api/v1/projects/{project_id}", headers=bob)).status_code == 404

    milestone = await client.post(
        f"/api/v1/projects/{project_id}/milestones",
        headers=alice,
        json={"title": "Design", "due_date": "2026-12-01"},
    )
    assert milestone.status_code == 201

    tasks = []
    for title in ["A", "B", "C"]:
        created = await client.post("/api/v1/items", headers=alice, json={
            "title": title, "item_type": "task", "project_id": project_id,
        })
        assert created.status_code == 201, created.text
        tasks.append(created.json()["id"])

    dep1 = await client.post("/api/v1/projects/dependencies", headers=alice, json={
        "task_id": tasks[1], "depends_on_id": tasks[0],
    })
    assert dep1.status_code == 201

    # A -> B -> C would be fine; C -> A creates a cycle.
    await client.post("/api/v1/projects/dependencies", headers=alice, json={
        "task_id": tasks[2], "depends_on_id": tasks[1],
    })
    cycle = await client.post("/api/v1/projects/dependencies", headers=alice, json={
        "task_id": tasks[0], "depends_on_id": tasks[2],
    })
    assert cycle.status_code == 400

    workspace = await client.get(f"/api/v1/projects/{project_id}", headers=alice)
    assert workspace.status_code == 200
    data = workspace.json()
    assert data["project"]["task_count"] == 3
    assert len(data["blocked"]) == 2

    foreign = await client.post("/api/v1/projects/dependencies", headers=bob, json={
        "task_id": tasks[0], "depends_on_id": tasks[1],
    })
    assert foreign.status_code == 404

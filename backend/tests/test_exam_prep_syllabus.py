"""Exam prep approval flow and syllabus parse/import review workflow."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"e{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_exam_prep_draft_then_approval(client: AsyncClient) -> None:
    alice = await _auth(client, 92001)
    bob = await _auth(client, 92002)
    exam = await client.post("/api/v1/items", headers=alice, json={
        "title": "Networks Final", "item_type": "exam", "course_name": "CS301",
        "start_at": "2026-12-20T09:00:00Z",
    })
    assert exam.status_code == 201
    exam_id = exam.json()["id"]

    # Suggestion is a draft only.
    suggested = await client.post("/api/v1/exam-prep/suggest", headers=alice, json={
        "exam_item_id": exam_id, "sessions": 3, "minutes_per_session": 45, "days_before": 6,
    })
    assert suggested.status_code == 200
    draft = suggested.json()
    assert len(draft["tasks"]) == 3
    assert draft["tasks"][0]["title"].startswith("Revise CS301")

    items_before = (await client.get("/api/v1/items", headers=alice)).json()
    assert all("session" not in i["title"] for i in items_before)

    assert (await client.get(f"/api/v1/exam-prep/{exam_id}", headers=bob)).status_code == 404

    approved = await client.post("/api/v1/exam-prep/approve", headers=alice, json={
        "exam_item_id": exam_id,
        "title": "Final revision plan",
        "tasks": draft["tasks"],
    })
    assert approved.status_code == 200, approved.text
    plan = approved.json()
    assert plan["total"] == 3 and plan["percent"] == 0
    assert all(t["status"] == "pending" for t in plan["tasks"])

    duplicate = await client.post("/api/v1/exam-prep/approve", headers=alice, json={
        "exam_item_id": exam_id, "title": "Again", "tasks": draft["tasks"][:1],
    })
    assert duplicate.status_code == 409


@pytest.mark.asyncio
async def test_syllabus_parse_review_and_import(client: AsyncClient) -> None:
    headers = await _auth(client, 92003)
    csv_data = (
        "title,type,due,course,priority,description\n"
        "HW1,assignment,2026-12-05,CS301,high,First homework\n"
        "Midterm,exam,2026-12-12,CS301,,Covers lectures 1-5\n"
        ",assignment,2026-12-20,CS301,,Missing title\n"
    )
    parsed = await client.post(
        "/api/v1/syllabus/parse",
        headers=headers,
        files={"file": ("syllabus.csv", csv_data.encode(), "text/csv")},
    )
    assert parsed.status_code == 200, parsed.text
    data = parsed.json()
    assert len(data["candidates"]) == 2
    assert data["skipped"] == 1
    assert data["candidates"][0]["priority"] == "high"
    assert data["candidates"][1]["item_type"] == "exam"

    # Nothing is created by parsing alone.
    assert (await client.get("/api/v1/items", headers=headers)).json() == []

    imported = await client.post("/api/v1/syllabus/import", headers=headers, json={
        "candidates": [
            {
                "title": c["title"], "item_type": c["item_type"],
                "due_at": c["due_at"], "course_name": c["course_name"],
            }
            for c in data["candidates"]
        ]
    })
    assert imported.status_code == 200, imported.text
    assert len(imported.json()) == 2

    bad = await client.post(
        "/api/v1/syllabus/parse", headers=headers,
        files={"file": ("syllabus.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert bad.status_code == 400

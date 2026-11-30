"""Academic: semesters, courses, ownership, and weighted grade calculation."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient


async def _auth(client: AsyncClient, tg_id: int):
    from tests.conftest import build_signed_init_data

    init = build_signed_init_data({"id": tg_id, "username": f"a{tg_id}"})
    resp = await client.post("/api/v1/auth/telegram", json={"init_data": init})
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_semester_course_and_grade_workflow(client: AsyncClient) -> None:
    alice = await _auth(client, 91001)
    bob = await _auth(client, 91002)

    semester = await client.post("/api/v1/semesters", headers=alice, json={
        "name": "Fall 2026", "start_date": "2026-09-01", "end_date": "2026-12-20",
    })
    assert semester.status_code == 201, semester.text
    semester_id = semester.json()["id"]

    course = await client.post("/api/v1/courses", headers=alice, json={
        "name": "Networks", "code": "CS301", "semester_id": semester_id,
        "grade_config": {"assignments": 40, "exams": 60},
    })
    assert course.status_code == 201, course.text
    course_id = course.json()["id"]

    # Bob cannot see Alice's course.
    assert (await client.get(f"/api/v1/courses/{course_id}", headers=bob)).status_code == 404

    tasks = []
    for title, grade, weight in [
        ("Lab 1", 18, 20), ("Exam", 45, 50),
    ]:
        created = await client.post("/api/v1/items", headers=alice, json={
            "title": title, "item_type": "exam" if title == "Exam" else "assignment",
            "course_id": course_id,
            "due_at": "2026-12-01T10:00:00Z",
        })
        assert created.status_code == 201, created.text
        item_id = created.json()["id"]
        graded = await client.patch(
            f"/api/v1/items/{item_id}/grade",
            headers=alice,
            json={
                "grade": grade,
                "max_grade": 20 if title == "Lab 1" else 50,
                "grade_weight": weight,
                "submitted_at": datetime.now(UTC).isoformat(),
            },
        )
        assert graded.status_code == 200
        tasks.append(item_id)

    grades = await client.get(f"/api/v1/courses/{course_id}/grades", headers=alice)
    assert grades.status_code == 200
    data = grades.json()
    assert data["current_percent"] == 90.0
    assert data["assessed_weight"] == 38.0  # 40*20% + 60*50% item weights
    assert len(data["categories"]) == 2

    workspace = await client.get(f"/api/v1/courses/{course_id}", headers=alice)
    assert len(workspace.json()["items"]) == 2

    # Foreign course id is rejected on item creation.
    bad = await client.post("/api/v1/items", headers=bob, json={
        "title": "Hack", "course_id": course_id,
    })
    assert bad.status_code == 404


@pytest.mark.asyncio
async def test_semester_date_validation(client: AsyncClient) -> None:
    headers = await _auth(client, 91003)
    invalid = await client.post("/api/v1/semesters", headers=headers, json={
        "name": "Bad", "start_date": "2026-12-01", "end_date": "2026-01-01",
    })
    assert invalid.status_code == 422

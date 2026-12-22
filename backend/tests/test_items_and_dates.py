from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Attachment, Reminder, ReminderStatus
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


@pytest.mark.asyncio
async def test_item_crud_ownership_and_timezone_update(client: AsyncClient) -> None:
    headers_a, _ = await _auth_headers(client, 101, "alice")
    headers_b, _ = await _auth_headers(client, 202, "bob")

    # Update Alice's timezone
    tz_resp = await client.patch(
        "/api/v1/auth/me",
        headers=headers_a,
        json={"timezone": "Asia/Singapore"},
    )
    assert tz_resp.status_code == 200
    assert tz_resp.json()["timezone"] == "Asia/Singapore"

    # Parse and create via natural language
    parse_resp = await client.post(
        "/api/v1/items/parse",
        headers=headers_a,
        json={"text": "CS201 Lab Report due 2026-12-03 18:00 high priority", "create": True},
    )
    assert parse_resp.status_code == 200
    item_id = parse_resp.json()["created_item"]["id"]
    assert parse_resp.json()["created_item"]["item_type"] == "assignment"
    assert parse_resp.json()["created_item"]["priority"] == "high"

    # Bob cannot read, update, complete, or delete Alice's item
    assert (await client.get(f"/api/v1/items/{item_id}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(f"/api/v1/items/{item_id}", headers=headers_b, json={"title": "Hacked"})
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/items/{item_id}/complete", headers=headers_b)
    ).status_code == 404
    assert (await client.delete(f"/api/v1/items/{item_id}", headers=headers_b)).status_code == 404

    # Alice can filter and delete her item
    list_resp = await client.get(
        "/api/v1/items",
        headers=headers_a,
        params={"item_type": "assignment", "search": "Lab Report"},
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    del_resp = await client.delete(f"/api/v1/items/{item_id}", headers=headers_a)
    assert del_resp.status_code == 204


@pytest.mark.asyncio
async def test_reschedule_preserves_attachments_and_shifts_reminder(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers, user_id = await _auth_headers(client, 303, "carol")

    start = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    remind = start - timedelta(minutes=30)
    create_resp = await client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": "Physics Seminar",
            "item_type": "event",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
            "remind_at": remind.isoformat(),
        },
    )
    assert create_resp.status_code == 201
    item_id = UUID(create_resp.json()["id"])

    att = Attachment(
        user_id=user_id,
        item_id=item_id,
        display_name="Seminar_Slides.pdf",
        original_filename="slides.pdf",
        mime_type="application/pdf",
        file_extension="pdf",
        size_bytes=1024,
        sha256_checksum="b" * 64,
        storage_key=f"{user_id}/slides.bin",
    )
    db_session.add(att)
    await db_session.commit()

    # Reschedule by +2 days
    new_start = start + timedelta(days=2)
    patch_resp = await client.patch(
        f"/api/v1/items/{item_id}",
        headers=headers,
        json={
            "start_at": new_start.isoformat(),
            "end_at": (new_start + timedelta(hours=1)).isoformat(),
        },
    )
    assert patch_resp.status_code == 200
    data = patch_resp.json()
    assert len(data["attachments"]) == 1
    assert data["attachments"][0]["display_name"] == "Seminar_Slides.pdf"
    assert "slides.bin" not in str(data)

    # Verify reminder shifted by +2 days
    rem = (
        await db_session.execute(
            select(Reminder).where(
                Reminder.item_id == item_id,
                Reminder.status == ReminderStatus.PENDING,
            )
        )
    ).scalar_one()
    rem_utc = (
        rem.remind_at.replace(tzinfo=UTC)
        if rem.remind_at.tzinfo is None
        else rem.remind_at
    )
    assert rem_utc == remind + timedelta(days=2)

    # Completing item cancels pending reminders
    comp_resp = await client.post(f"/api/v1/items/{item_id}/complete", headers=headers)
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "completed"
    await db_session.refresh(rem)
    assert rem.status == ReminderStatus.CANCELLED


@pytest.mark.asyncio
async def test_date_detail_groups_attachments_separately_and_respects_timezone(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    headers, user_id = await _auth_headers(client, 404, "dave")
    await client.patch("/api/v1/auth/me", headers=headers, json={"timezone": "Asia/Singapore"})

    # 2026-12-01 00:30 SGT == 2026-11-30 16:30 UTC
    r1 = await client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": "CS301 Assignment A",
            "item_type": "assignment",
            "priority": "high",
            "due_at": "2026-12-01T00:30:00+08:00",
        },
    )
    r2 = await client.post(
        "/api/v1/items",
        headers=headers,
        json={
            "title": "ENG102 Essay B",
            "item_type": "assignment",
            "priority": "medium",
            "due_at": "2026-12-01T14:00:00+08:00",
        },
    )
    assert r1.status_code == 201 and r2.status_code == 201
    id1, id2 = UUID(r1.json()["id"]), UUID(r2.json()["id"])

    db_session.add_all([
        Attachment(
            user_id=user_id,
            item_id=id1,
            display_name="CS301_Prompt.pdf",
            original_filename="prompt.pdf",
            mime_type="application/pdf",
            file_extension="pdf",
            size_bytes=500,
            sha256_checksum="1" * 64,
            storage_key=f"{user_id}/a1.bin",
        ),
        Attachment(
            user_id=user_id,
            item_id=id2,
            display_name="ENG102_Rubric.docx",
            original_filename="rubric.docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_extension="docx",
            size_bytes=900,
            sha256_checksum="2" * 64,
            storage_key=f"{user_id}/a2.bin",
        ),
    ])
    await db_session.commit()

    # Query 2026-12-01 in Asia/Singapore -> both items appear with separated attachments
    sgt_resp = await client.get("/api/v1/dates/2026-12-01", headers=headers)
    assert sgt_resp.status_code == 200
    sgt_data = sgt_resp.json()
    assert sgt_data["timezone"] == "Asia/Singapore"
    assert sgt_data["summary"]["total"] == 2
    assert sgt_data["summary"]["total_attachments"] == 2
    groups = sgt_data["attachments_by_item"]
    assert len(groups) == 2
    assert groups[0]["attachments"][0]["display_name"] == "CS301_Prompt.pdf"
    assert groups[1]["attachments"][0]["display_name"] == "ENG102_Rubric.docx"

    # Query 2026-11-30 in UTC -> only Assignment A (16:30 UTC) appears
    utc_resp = await client.get("/api/v1/dates/2026-11-30", headers=headers, params={"tz": "UTC"})
    assert utc_resp.status_code == 200
    utc_data = utc_resp.json()
    assert utc_data["summary"]["total"] == 1
    assert utc_data["items"][0]["title"] == "CS301 Assignment A"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(document.cookie)",
        " JavaScript:alert(1)",
        "data:text/html,<script>",
        "//evil",
    ],
)
async def test_submission_link_rejects_script_urls(client, link: str) -> None:
    from tests.conftest import build_signed_init_data

    resp = await client.post(
        "/api/v1/auth/telegram",
        json={"init_data": build_signed_init_data({"id": 96001, "username": "link_u"})},
    )
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    bad = await client.post(
        "/api/v1/items", headers=headers, json={"title": "Essay", "submission_link": link}
    )
    assert bad.status_code == 422

    good = await client.post(
        "/api/v1/items", headers=headers,
        json={"title": "Essay", "submission_link": "https://lms.example.edu/submit/1"},
    )
    assert good.status_code == 201, good.text
    patched = await client.patch(
        f"/api/v1/items/{good.json()['id']}", headers=headers, json={"submission_link": link}
    )
    assert patched.status_code == 422

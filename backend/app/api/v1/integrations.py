"""Third-party integrations: Google Calendar OAuth 2.0 and sync."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import (
    SecurityError,
    create_access_token,
    decode_access_token,
)
from app.db.session import get_db
from app.models.calendar_item import CalendarItem, GoogleSyncStatus
from app.models.user import User
from app.services.google_calendar import GoogleCalendarError, GoogleCalendarService

router = APIRouter(prefix="/integrations/google", tags=["integrations"])


def state_token(user_id: UUID, settings: Settings) -> str:
    """Short-lived signed JWT used as the OAuth state (CSRF protection)."""
    return create_access_token(
        subject=str(user_id),
        secret_key=settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
        expires_minutes=10,
        extra_claims={"purpose": "google_oauth_state"},
    )


# ---------------------------------------------------------------------------
# Authorize
# ---------------------------------------------------------------------------
@router.get("/authorize")
async def google_authorize(
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Return the Google OAuth authorization URL for the authenticated user."""
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Google Calendar OAuth is not configured.",
        )

    # The GoogleCalendarService.authorization_url logic is self-contained;
    # reproduce it here without opening a throwaway DB session.
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar",
        "access_type": "offline",
        "prompt": "consent",
        "state": state_token(current_user.id, settings),
    }
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    return {"authorization_url": auth_url}


# ---------------------------------------------------------------------------
# Callback (called by Google after user consent)
# ---------------------------------------------------------------------------
@router.get("/callback")
async def google_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Handle the Google OAuth redirect and persist encrypted tokens."""
    if error:
        return HTMLResponse(
            "<html><body><h3>Google Calendar connection cancelled.</h3>"
            "<script>window.close()</script></body></html>"
        )
    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing OAuth code or state.",
        )

    try:
        payload = decode_access_token(
            state,
            secret_key=settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )
        if payload.get("purpose") != "google_oauth_state":
            raise SecurityError("Invalid state purpose.")
        user_id = UUID(payload["sub"])
    except (SecurityError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired OAuth state.",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    service = GoogleCalendarService(db=db, settings=settings, user=user)
    try:
        await service.exchange_code(code)
    except GoogleCalendarError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    mini_app = settings.TELEGRAM_MINI_APP_URL or "https://web.telegram.org"
    return HTMLResponse(
        "<html><body><h3>✅ Google Calendar connected!</h3>"
        "<p>You can close this window and return to ChronoMate.</p>"
        f"<script>if(window.opener){{window.opener.postMessage({{'type':'chronomate:google_connected'}},'{mini_app}');window.close();}}</script>"
        "</body></html>"
    )


# ---------------------------------------------------------------------------
# Disconnect
# ---------------------------------------------------------------------------
@router.post("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
async def google_disconnect(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    service = GoogleCalendarService(db=db, settings=settings, user=current_user)
    await service.disconnect()


# ---------------------------------------------------------------------------
# Sync pending items to Google Calendar
# ---------------------------------------------------------------------------
@router.post("/sync")
async def google_sync(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, int]:
    """Push items awaiting Google Calendar sync and pull recent events."""
    if not current_user.google_calendar_connected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Calendar not connected.",
        )
    service = GoogleCalendarService(db=db, settings=settings, user=current_user)
    pushed = 0
    errors = 0
    async with httpx.AsyncClient() as client:
        # Push pending items.
        stmt = select(CalendarItem).where(
            CalendarItem.user_id == current_user.id,
            CalendarItem.google_sync_status == GoogleSyncStatus.PENDING_PUSH,
        )
        items = list((await db.execute(stmt)).scalars().all())
        now = datetime.now(UTC)
        window_min = now - timedelta(days=30)
        window_max = now + timedelta(days=365)
        for item in items:
            try:
                # Materialized occurrences are expanded by Google from the
                # master's RRULE; pushing each one would duplicate events.
                if item.is_occurrence:
                    item.google_sync_status = GoogleSyncStatus.SYNCED
                    continue
                if item.start_at is None and item.due_at is None:
                    item.google_sync_status = GoogleSyncStatus.ERROR
                    continue
                start = item.start_at or item.due_at
                end = item.end_at or (start + timedelta(hours=1))
                if item.google_event_id:
                    await service.update_event(
                        client,
                        event_id=item.google_event_id,
                        title=item.title,
                        description=item.description,
                        start=start,
                        end=end,
                        timezone=item.timezone,
                        location=item.location,
                        recurrence_rule=item.recurrence_rule,
                    )
                else:
                    event_id = await service.create_event(
                        client,
                        title=item.title,
                        description=item.description,
                        start=start,
                        end=end,
                        timezone=item.timezone,
                        location=item.location,
                        recurrence_rule=item.recurrence_rule,
                    )
                    item.google_event_id = event_id
                item.google_sync_status = GoogleSyncStatus.SYNCED
                pushed += 1
            except Exception:  # noqa: BLE001
                item.google_sync_status = GoogleSyncStatus.ERROR
                errors += 1
        await db.commit()

        # Pull recent Google events (informational).
        try:
            g_events = await service.list_events(
                client, time_min=window_min, time_max=window_max
            )
        except Exception:  # noqa: BLE001
            g_events = []

    return {"pushed": pushed, "errors": errors, "google_events_seen": len(g_events)}

__all__ = ["router"]

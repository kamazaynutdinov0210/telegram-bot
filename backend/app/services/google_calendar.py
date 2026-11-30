"""Google Calendar OAuth 2.0 integration with encrypted token storage.

ChronoMate connects a user's Google Calendar so events can be pushed to and
pulled from Google. OAuth tokens are encrypted at rest with Fernet and never
logged.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import Settings
from app.core.security import SecurityError, TokenCipher
from app.db.session import AsyncSession
from app.models.user import User

GOOGLE_AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_BASE = "https://www.googleapis.com/calendar/v3"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar"


class GoogleCalendarError(SecurityError):
    """Raised when Google Calendar API or OAuth operations fail."""


class GoogleCalendarService:
    """OAuth 2.0 flow and Calendar API client for a single user."""

    def __init__(self, db: AsyncSession, settings: Settings, user: User) -> None:
        self.db = db
        self.settings = settings
        self.user = user
        self.cipher = TokenCipher(settings.OAUTH_ENCRYPTION_KEY)

    # ------------------------------------------------------------------ tokens
    def _decrypted_tokens(self) -> dict[str, Any] | None:
        if not self.user.encrypted_google_tokens:
            return None
        try:
            plaintext = self.cipher.decrypt(self.user.encrypted_google_tokens)
            return json.loads(plaintext)
        except Exception:
            return None

    def _encrypt_tokens(self, tokens: dict[str, Any]) -> str:
        return self.cipher.encrypt(json.dumps(tokens))

    def is_connected(self) -> bool:
        tokens = self._decrypted_tokens()
        return bool(tokens and tokens.get("access_token"))

    async def _refresh_access_token(self, client: httpx.AsyncClient) -> str:
        tokens = self._decrypted_tokens()
        if not tokens or not tokens.get("refresh_token"):
            raise GoogleCalendarError("No refresh token available; reconnect Google Calendar.")
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": self.settings.GOOGLE_CLIENT_ID,
                "client_secret": self.settings.GOOGLE_CLIENT_SECRET,
                "refresh_token": tokens["refresh_token"],
                "grant_type": "refresh_token",
            },
            timeout=30,
        )
        if resp.status_code != 200:
            raise GoogleCalendarError(f"Token refresh failed: {resp.text}")
        data = resp.json()
        new_access = data["access_token"]
        expires_in = int(data.get("expires_in", 3600))
        tokens["access_token"] = new_access
        tokens["expires_at"] = time.time() + expires_in
        if "refresh_token" in data:
            tokens["refresh_token"] = data["refresh_token"]
        self.user.encrypted_google_tokens = self._encrypt_tokens(tokens)
        self.user.google_calendar_connected = True
        await self.db.commit()
        return new_access

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        tokens = self._decrypted_tokens()
        if not tokens or not tokens.get("access_token"):
            raise GoogleCalendarError("Google Calendar not connected.")
        expires_at = float(tokens.get("expires_at", 0))
        if time.time() >= expires_at - 60:  # refresh 1 minute before expiry
            return await self._refresh_access_token(client)
        return str(tokens["access_token"])

    async def _headers(self, client: httpx.AsyncClient) -> dict[str, str]:
        token = await self._access_token(client)
        return {"Authorization": f"Bearer {token}"}

    # ---------------------------------------------------------- OAuth flow
    def authorization_url(self, state: str) -> str:
        params = {
            "client_id": self.settings.GOOGLE_CLIENT_ID,
            "redirect_uri": self.settings.GOOGLE_REDIRECT_URI,
            "response_type": "code",
            "scope": CALENDAR_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{GOOGLE_AUTH_BASE}?{urlencode(params)}"

    async def exchange_code(self, code: str) -> None:
        """Exchange an OAuth authorization code for tokens and store them."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": self.settings.GOOGLE_CLIENT_ID,
                    "client_secret": self.settings.GOOGLE_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": self.settings.GOOGLE_REDIRECT_URI,
                },
                timeout=30,
            )
            if resp.status_code != 200:
                raise GoogleCalendarError(f"OAuth token exchange failed: {resp.text}")
            data = resp.json()
        tokens = {
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token"),
            "expires_at": time.time() + int(data.get("expires_in", 3600)),
        }
        if not tokens["refresh_token"]:
            raise GoogleCalendarError("No refresh token returned (prompt=consent required).")
        self.user.encrypted_google_tokens = self._encrypt_tokens(tokens)
        self.user.google_calendar_connected = True
        # Resolve the user's primary Google Calendar ID.
        await self._resolve_calendar_id(client)
        await self.db.commit()

    async def _resolve_calendar_id(self, client: httpx.AsyncClient) -> None:
        headers = await self._headers(client)
        resp = await client.get(
            f"{GOOGLE_CALENDAR_BASE}/users/me/calendarList",
            headers=headers,
            timeout=30,
        )
        if resp.status_code == 200:
            items = resp.json().get("items", [])
            primary = next((i for i in items if i.get("primary")), items[0] if items else None)
            if primary:
                self.user.google_calendar_id = primary["id"]

    async def disconnect(self) -> None:
        self.user.encrypted_google_tokens = None
        self.user.google_calendar_connected = False
        self.user.google_calendar_id = None
        await self.db.commit()

    # -------------------------------------------------------- Calendar API
    async def list_events(
        self,
        client: httpx.AsyncClient,
        *,
        calendar_id: str | None = None,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
    ) -> list[dict[str, Any]]:
        cal_id = calendar_id or self.user.google_calendar_id or "primary"
        params: dict[str, Any] = {
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": 250,
        }
        if time_min:
            params["timeMin"] = time_min.astimezone(UTC).isoformat()
        if time_max:
            params["timeMax"] = time_max.astimezone(UTC).isoformat()
        headers = await self._headers(client)
        resp = await client.get(
            f"{GOOGLE_CALENDAR_BASE}/calendars/{cal_id}/events",
            headers=headers,
            params=params,
            timeout=30,
        )
        if resp.status_code == 401:
            headers = await self._headers(client)  # force refresh already handled
            resp = await client.get(
                f"{GOOGLE_CALENDAR_BASE}/calendars/{cal_id}/events",
                headers=headers,
                params=params,
                timeout=30,
            )
        resp.raise_for_status()
        return resp.json().get("items", [])

    async def create_event(
        self,
        client: httpx.AsyncClient,
        *,
        calendar_id: str | None = None,
        title: str,
        description: str | None = None,
        start: datetime,
        end: datetime,
        timezone: str = "UTC",
        location: str | None = None,
        recurrence_rule: str | None = None,
    ) -> str:
        cal_id = calendar_id or self.user.google_calendar_id or "primary"
        body: dict[str, Any] = {
            "summary": title,
            "description": description or "",
            "start": {"dateTime": start.astimezone(UTC).isoformat(), "timeZone": timezone},
            "end": {"dateTime": end.astimezone(UTC).isoformat(), "timeZone": timezone},
        }
        if location:
            body["location"] = location
        if recurrence_rule:
            body["recurrence"] = [f"RRULE:{recurrence_rule}"]
        headers = await self._headers(client)
        headers["Content-Type"] = "application/json"
        resp = await client.post(
            f"{GOOGLE_CALENDAR_BASE}/calendars/{cal_id}/events",
            headers=headers,
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        return str(resp.json()["id"])

    async def update_event(
        self,
        client: httpx.AsyncClient,
        *,
        event_id: str,
        calendar_id: str | None = None,
        title: str,
        description: str | None = None,
        start: datetime,
        end: datetime,
        timezone: str = "UTC",
        location: str | None = None,
        recurrence_rule: str | None = None,
    ) -> None:
        cal_id = calendar_id or self.user.google_calendar_id or "primary"
        body: dict[str, Any] = {
            "summary": title,
            "description": description or "",
            "start": {"dateTime": start.astimezone(UTC).isoformat(), "timeZone": timezone},
            "end": {"dateTime": end.astimezone(UTC).isoformat(), "timeZone": timezone},
        }
        if location:
            body["location"] = location
        if recurrence_rule:
            body["recurrence"] = [f"RRULE:{recurrence_rule}"]
        headers = await self._headers(client)
        headers["Content-Type"] = "application/json"
        resp = await client.put(
            f"{GOOGLE_CALENDAR_BASE}/calendars/{cal_id}/events/{event_id}",
            headers=headers,
            json=body,
            timeout=30,
        )
        resp.raise_for_status()

    async def delete_event(
        self,
        client: httpx.AsyncClient,
        *,
        event_id: str,
        calendar_id: str | None = None,
    ) -> None:
        cal_id = calendar_id or self.user.google_calendar_id or "primary"
        headers = await self._headers(client)
        resp = await client.delete(
            f"{GOOGLE_CALENDAR_BASE}/calendars/{cal_id}/events/{event_id}",
            headers=headers,
            timeout=30,
        )
        if resp.status_code not in (200, 204, 404):
            resp.raise_for_status()

__all__ = [
    "GoogleCalendarError",
    "GoogleCalendarService",
    "CALENDAR_SCOPE",
    "GOOGLE_AUTH_BASE",
    "GOOGLE_TOKEN_URL",
]

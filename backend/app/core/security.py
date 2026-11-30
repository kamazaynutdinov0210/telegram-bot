from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import jwt
from cryptography.fernet import Fernet, InvalidToken


class SecurityError(Exception):
    """Raised when an authentication, authorization, or validation check fails."""


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 300,
    now_ts: int | None = None,
) -> dict[str, Any]:
    """
    Validate Telegram Mini App `initData` using HMAC-SHA256 per Telegram's spec.

    1. Parse query string pairs.
    2. Extract `hash` and build `data_check_string` sorted alphabetically by key.
    3. Compute secret_key = HMAC_SHA256(key=b"WebAppData", msg=bot_token.encode()).
    4. Compute expected_hash = HMAC_SHA256(key=secret_key, msg=data_check_string.encode()).
    5. Compare with constant-time hmac.compare_digest and enforce `auth_date` freshness.
    """
    if not init_data or not bot_token:
        raise SecurityError("Missing Telegram initData or bot token.")

    parsed = dict(urllib.parse.parse_qsl(init_data, strict_parsing=False))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise SecurityError("Missing hash in Telegram initData.")

    auth_date_raw = parsed.get("auth_date")
    if not auth_date_raw or not auth_date_raw.isdigit():
        raise SecurityError("Missing or invalid auth_date in Telegram initData.")

    current_ts = now_ts if now_ts is not None else int(time.time())
    auth_date = int(auth_date_raw)
    if current_ts - auth_date > max_age_seconds:
        raise SecurityError("Telegram initData has expired.")
    if auth_date - current_ts > 60:
        raise SecurityError("Telegram initData auth_date is in the future.")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(
        key=b"WebAppData",
        msg=bot_token.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        key=secret_key,
        msg=data_check_string.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise SecurityError("Invalid Telegram initData signature.")

    result: dict[str, Any] = dict(parsed)
    if "user" in result:
        try:
            result["user"] = json.loads(result["user"])
        except json.JSONDecodeError as exc:
            raise SecurityError("Malformed user JSON in Telegram initData.") from exc
    return result


def create_access_token(
    subject: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 60,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Issue a signed JWT for authenticated Mini App API sessions."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    """Decode and validate a session JWT."""
    try:
        return jwt.decode(token, secret_key, algorithms=[algorithm])
    except jwt.PyJWTError as exc:
        raise SecurityError("Invalid or expired access token.") from exc


class TokenCipher:
    """Encrypts and decrypts sensitive OAuth tokens at rest using Fernet."""

    def __init__(self, fernet_key: str) -> None:
        try:
            self._fernet = Fernet(fernet_key.encode("utf-8"))
        except Exception as exc:
            raise SecurityError("Invalid OAuth encryption key configuration.") from exc

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise SecurityError("Failed to decrypt stored OAuth token.") from exc


def create_file_access_token(
    attachment_id: UUID | str,
    user_id: UUID | str,
    secret_key: str,
    ttl_seconds: int = 300,
    disposition: str = "inline",
    now_ts: int | None = None,
) -> str:
    """Create a short-lived HMAC-signed token authorizing access to a single attachment."""
    current_ts = now_ts if now_ts is not None else int(time.time())
    payload = {
        "aid": str(attachment_id),
        "uid": str(user_id),
        "disp": disposition,
        "exp": current_ts + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        secret_key.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_file_access_token(
    token: str,
    expected_attachment_id: UUID | str,
    secret_key: str,
    now_ts: int | None = None,
) -> dict[str, Any]:
    """Verify a short-lived attachment access token and return its claims."""
    if "." not in token:
        raise SecurityError("Malformed file access token.")
    b64_payload, provided_sig = token.split(".", 1)
    expected_sig = hmac.new(
        secret_key.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise SecurityError("Invalid file access token signature.")

    padding = "=" * (-len(b64_payload) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    except Exception as exc:
        raise SecurityError("Corrupted file access token payload.") from exc

    current_ts = now_ts if now_ts is not None else int(time.time())
    if int(payload.get("exp", 0)) < current_ts:
        raise SecurityError("File access token has expired.")
    if payload.get("aid") != str(expected_attachment_id):
        raise SecurityError("File access token does not match attachment.")
    return payload


_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._ -]+")


def sanitize_display_name(name: str, max_length: int = 180) -> str:
    """Sanitize a user-provided filename, stripping path separators and control chars."""
    cleaned = name.replace("\x00", "").replace("/", "_").replace("\\", "_").strip()
    while ".." in cleaned:
        cleaned = cleaned.replace("..", "_")
    cleaned = _UNSAFE_FILENAME_CHARS.sub("_", cleaned)
    cleaned = cleaned.lstrip(".")
    if not cleaned:
        cleaned = "attachment"
    return cleaned[:max_length]


def create_signed_state(
    user_id: UUID | str,
    secret_key: str,
    ttl_seconds: int = 600,
    now_ts: int | None = None,
) -> str:
    """Create a short-lived signed state token for OAuth CSRF protection."""
    current_ts = now_ts if now_ts is not None else int(time.time())
    payload = {
        "uid": str(user_id),
        "exp": current_ts + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        secret_key.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_signed_state(
    token: str,
    expected_user_id: UUID | str,
    secret_key: str,
    now_ts: int | None = None,
) -> None:
    """Verify a signed OAuth state token matches the expected user and is fresh."""
    if "." not in token:
        raise SecurityError("Malformed OAuth state token.")
    b64_payload, provided_sig = token.split(".", 1)
    expected_sig = hmac.new(
        secret_key.encode("utf-8"),
        b64_payload.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_sig, provided_sig):
        raise SecurityError("Invalid OAuth state signature.")
    padding = "=" * (-len(b64_payload) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    except Exception as exc:
        raise SecurityError("Corrupted OAuth state payload.") from exc
    current_ts = now_ts if now_ts is not None else int(time.time())
    if int(payload.get("exp", 0)) < current_ts:
        raise SecurityError("OAuth state token has expired.")
    if payload.get("uid") != str(expected_user_id):
        raise SecurityError("OAuth state token does not match user.")


def resolve_safe_storage_path(storage_root: Path, storage_key: str) -> Path:
    """
    Resolve an opaque storage key inside `storage_root`, rejecting any path traversal attempt.
    """
    if not storage_key or "\x00" in storage_key:
        raise SecurityError("Invalid storage key.")
    root_resolved = storage_root.resolve()
    candidate = (root_resolved / storage_key).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise SecurityError("Path traversal detected in storage key.") from exc
    if candidate == root_resolved:
        raise SecurityError("Storage key cannot point to storage root.")
    return candidate

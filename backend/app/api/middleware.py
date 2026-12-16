"""API protection middleware: request IDs, security headers, body caps, rate limits.

Rate limiting uses Redis when it is reachable (correct across multiple API
instances) and falls back to a per-process in-memory fixed window otherwise.
The in-memory fallback is documented as single-instance only.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings

logger = logging.getLogger("chronomate.api")

REQUEST_ID_HEADER = "X-Request-ID"
_RATE_LIMIT_WINDOW_SECONDS = 60
_BACKUP_RESTORE_PREFIX = "/api/v1/backup/restore"
_AUTH_PREFIX = "/api/v1/auth/"

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "X-XSS-Protection": "0",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cache-Control": "no-store",
}


class _BodyTooLarge(Exception):
    """Raised internally when a streamed request body exceeds the cap."""


def _clean_request_id(value: str | None) -> str:
    if value and 0 < len(value) <= 128:
        if all(ch.isalnum() or ch in "-_." for ch in value):
            return value
    return uuid.uuid4().hex


def _client_ip(scope: Scope, trust_proxy: bool, proxy_hops: int = 1) -> str:
    """Resolve the client address used for rate limiting.

    Each trusted proxy appends the address it received the request from, so the
    client is the ``proxy_hops``-th entry from the RIGHT. Entries further left
    are client-supplied and must never be trusted (they would let anyone pick
    their own rate-limit bucket).
    """
    if trust_proxy:
        forwarded = Headers(scope=scope).get("x-forwarded-for")
        if forwarded:
            entries = [part.strip() for part in forwarded.split(",") if part.strip()]
            if entries:
                hops = max(1, proxy_hops)
                return entries[-hops] if len(entries) >= hops else entries[0]
    client = scope.get("client")
    return client[0] if client else "unknown"


class _MemoryWindow:
    """Per-process fixed-window counter. Single-instance fallback only."""

    def __init__(self) -> None:
        self._hits: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def increment(self, key: str, window: int) -> tuple[int, float]:
        now = time.monotonic()
        async with self._lock:
            count, reset_at = self._hits.get(key, (0, now + window))
            if now >= reset_at:
                count, reset_at = 0, now + window
            count += 1
            self._hits[key] = (count, reset_at)
            if len(self._hits) > 10_000:
                self._hits = {k: v for k, v in self._hits.items() if v[1] > now}
            return count, max(reset_at - now, 1.0)


class RateLimiter:
    """Redis-backed fixed-window limiter with a safe in-memory fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._memory = _MemoryWindow()
        self._redis: Any | None = None
        self._redis_checked = False
        self._redis_lock = asyncio.Lock()

    async def _ensure_redis(self) -> None:
        if self._redis_checked or not self._settings.REDIS_URL:
            return
        async with self._redis_lock:
            if self._redis_checked:
                return
            self._redis_checked = True
            try:
                import redis.asyncio as redis_asyncio

                client = redis_asyncio.from_url(
                    self._settings.REDIS_URL,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                )
                await client.ping()
                self._redis = client
                logger.info("Rate limiter backend: redis")
            except Exception:  # noqa: BLE001 - optional dependency / unreachable
                logger.warning(
                    "Redis unavailable for rate limiting; using in-memory backend "
                    "(single instance only)."
                )

    async def _redis_increment(self, key: str, window: int) -> tuple[int, float]:
        assert self._redis is not None
        count = int(await self._redis.incr(key))
        if count == 1:
            await self._redis.expire(key, window)
        ttl = await self._redis.ttl(key)
        return count, max(float(ttl if ttl and ttl > 0 else window), 1.0)

    async def hit(
        self, key: str, limit: int, window: int = _RATE_LIMIT_WINDOW_SECONDS
    ) -> tuple[bool, int]:
        """Register one hit. Returns (allowed, retry_after_seconds)."""
        await self._ensure_redis()
        if self._redis is not None:
            try:
                count, retry_after = await self._redis_increment(key, window)
                return count <= limit, int(retry_after)
            except Exception:  # noqa: BLE001 - degrade gracefully
                logger.warning("Redis rate limiter failed; falling back to memory.")
                self._redis = None
        count, retry_after = await self._memory.increment(key, window)
        return count <= limit, int(retry_after)

    async def close(self) -> None:
        if self._redis is not None:
            try:
                await self._redis.aclose()
            except Exception:  # noqa: BLE001
                pass
            self._redis = None


def _error_payload(detail: Any, code: str, request_id: str) -> dict[str, Any]:
    return {"detail": detail, "code": code, "request_id": request_id}


class RequestContextMiddleware:
    """Pure ASGI middleware so request bodies can be capped while streaming."""

    def __init__(self, app: ASGIApp, settings: Settings, limiter: RateLimiter) -> None:
        self.app = app
        self.settings = settings
        self.limiter = limiter

    def _body_limit(self, path: str) -> int:
        if path.startswith(_BACKUP_RESTORE_PREFIX):
            return self.settings.max_backup_size_bytes
        return self.settings.max_request_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        request_id = _clean_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER))
        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        response_started = False
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started, status_code
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                for name, value in _SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                if self.settings.APP_ENV.lower() == "production":
                    headers.setdefault(
                        "Strict-Transport-Security",
                        "max-age=31536000; includeSubDomains",
                    )
                    headers.setdefault(
                        "Content-Security-Policy",
                        "default-src 'none'; frame-ancestors 'none'",
                    )
            await send(message)

        if self.settings.RATE_LIMIT_ENABLED:
            bucket = "auth" if path.startswith(_AUTH_PREFIX) else "api"
            limit = (
                self.settings.AUTH_RATE_LIMIT_PER_MINUTE
                if bucket == "auth"
                else self.settings.RATE_LIMIT_REQUESTS_PER_MINUTE
            )
            ip = _client_ip(
                scope, self.settings.TRUST_PROXY_HEADERS, self.settings.TRUSTED_PROXY_HOPS
            )
            allowed, retry_after = await self.limiter.hit(f"rl:{bucket}:{ip}", limit)
            if not allowed:
                payload = _error_payload(
                    "Too many requests. Please slow down.",
                    "rate_limited",
                    request_id,
                )
                response = JSONResponse(
                    status_code=429,
                    content=payload,
                    headers={"Retry-After": str(retry_after)},
                )
                await response(scope, receive, send_wrapper)
                return

        max_body = self._body_limit(path)
        content_length = Headers(scope=scope).get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_body:
                    await self._reject(
                        scope,
                        send_wrapper,
                        request_id,
                        413,
                        "Request body too large.",
                        "request_too_large",
                    )
                    return
            except ValueError:
                await self._reject(
                    scope,
                    send_wrapper,
                    request_id,
                    400,
                    "Invalid Content-Length header.",
                    "invalid_content_length",
                )
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_body:
                    raise _BodyTooLarge
            return message

        started = time.perf_counter()
        try:
            await self.app(scope, limited_receive, send_wrapper)
        except _BodyTooLarge:
            if response_started:
                raise
            await self._reject(
                scope,
                send_wrapper,
                request_id,
                413,
                "Request body too large.",
                "request_too_large",
            )
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "request method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
                scope.get("method", "?"),
                path,
                status_code,
                duration_ms,
                request_id,
            )

    async def _reject(
        self,
        scope: Scope,
        send: Send,
        request_id: str,
        status_code: int,
        detail: str,
        code: str,
    ) -> None:
        response = JSONResponse(
            status_code=status_code,
            content=_error_payload(detail, code, request_id),
        )
        await response(scope, receive=_empty_receive, send=send)


async def _empty_receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


def _error_response(
    status_code: int,
    content: dict[str, object],
    request_id: str,
    *,
    settings: Settings | None = None,
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a consistent error response with correlation + security headers."""
    response = JSONResponse(status_code=status_code, content=content)
    response.headers[REQUEST_ID_HEADER] = request_id
    for name, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if settings is not None and settings.APP_ENV.lower() == "production":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'",
        )
    for key, value in (extra_headers or {}).items():
        response.headers.setdefault(key, value)
    return response


def _status_code_name(status_code: int) -> str:
    return {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "conflict",
        413: "request_too_large",
        415: "unsupported_media_type",
        422: "validation_error",
        429: "rate_limited",
    }.get(status_code, "error")


def install_error_handlers(app: FastAPI) -> None:
    """Register consistent, backward-compatible error envelopes."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "")
        settings = getattr(request.app.state, "settings", None)
        return _error_response(
            status_code=exc.status_code,
            content=_error_payload(
                exc.detail, _status_code_name(exc.status_code), request_id
            ),
            request_id=request_id,
            settings=settings,
            extra_headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "")
        return _error_response(
            status_code=422,
            content=_error_payload(
                jsonable_encoder(exc.errors()), "validation_error", request_id
            ),
            request_id=request_id,
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "")
        settings = getattr(request.app.state, "settings", None)
        logger.exception(
            "unhandled exception method=%s path=%s request_id=%s",
            request.method,
            request.url.path,
            request_id,
        )
        return _error_response(
            status_code=500,
            content=_error_payload(
                "Internal server error.", "internal_error", request_id
            ),
            request_id=request_id,
            settings=settings,
        )

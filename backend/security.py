"""Security utilities: constant-time admin auth, ephemeral rate limiting, size caps, security headers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


def verify_admin_token(provided_token: str, configured_token: str) -> None:
    """Validate X-Admin-Token in constant time."""
    if not configured_token or not provided_token:
        raise HTTPException(status_code=401, detail="Admin authentication required")
    if not hmac.compare_digest(provided_token.encode("utf-8"), configured_token.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid admin credentials")


class EphemeralRateLimiter:
    """In-memory sliding-window rate limiter using an ephemeral keyed hash.

    Client identifiers are hashed with a process-local random salt strictly in RAM
    and are never logged or persisted to the database.
    """

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._salt = secrets.token_bytes(32)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _bucket_key(self, request: Request, scope: str) -> str:
        forwarded = request.headers.get("x-forwarded-for", "")
        raw_client = forwarded.split(",")[0].strip() if forwarded else (
            request.client.host if request.client else "unknown"
        )
        digest = hashlib.sha256(self._salt + f"{scope}:{raw_client}".encode("utf-8")).hexdigest()[:24]
        return f"{scope}:{digest}"

    def check(self, request: Request, scope: str, limit: int) -> None:
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = self._bucket_key(request, scope)
        dq = self._hits[key]
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry_after = max(1, int(self.window_seconds - (now - dq[0])))
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please pause briefly and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        dq.append(now)

    def reset(self) -> None:
        self._hits.clear()


class MaxBodySizeMiddleware(BaseHTTPMiddleware):
    """Rejects oversized payloads before FastAPI parses JSON."""

    def __init__(self, app, max_bytes: int = 32768) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > self.max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": f"Request payload exceeds {self.max_bytes} bytes limit"},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header"})

        if request.method in {"POST", "PUT", "PATCH"}:
            body = await request.body()
            if len(body) > self.max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request payload exceeds {self.max_bytes} bytes limit"},
                )

        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds baseline security headers and prevents caching of admin endpoints."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith("/api/admin"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"
        return response

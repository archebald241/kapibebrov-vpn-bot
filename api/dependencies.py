"""Request guards. Role checks happen here, not only in the Mini App UI."""

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from api.auth import Session, http_auth_error, read_token
from api.auth import AuthError
from api.settings import Settings


class RateLimiter:
    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def enforce_rate(request: Request, scope: str, limit: int, window: float = 60):
    limiter: RateLimiter = request.app.state.limiter
    if not limiter.allow(f"{scope}:{client_key(request)}", limit, window):
        raise HTTPException(status_code=429, detail="Too many requests")


def require_session(request: Request) -> Session:
    enforce_rate(request, "api", 120)
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Bearer session is required")
    token = header.split(" ", 1)[1].strip()
    settings = get_settings(request)
    try:
        return read_token(settings.session_secret, token)
    except AuthError as exc:
        raise http_auth_error(exc) from exc


def require_admin(request: Request) -> Session:
    session = require_session(request)
    if session.role != "admin" or session.telegram_id not in get_settings(request).admin_ids:
        raise HTTPException(status_code=403, detail="Admin role required")
    return session

"""Telegram WebApp initData checks and short-lived bearer sessions."""

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
from dataclasses import dataclass

from fastapi import HTTPException


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class Session:
    telegram_id: int
    role: str
    expires_at: int


def validate_init_data(init_data: str, bot_token: str, *, max_age: int = 86400, now: float | None = None) -> dict:
    if not bot_token:
        raise AuthError("Bot token is not configured")
    try:
        parsed = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError as exc:
        raise AuthError("Malformed init data") from exc
    received = parsed.pop("hash", None)
    if not received or "user" not in parsed or "auth_date" not in parsed:
        raise AuthError("init data is missing required fields")
    data_check = "\n".join(f"{key}={parsed[key]}" for key in sorted(parsed))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise AuthError("init data signature is invalid")
    try:
        auth_date = int(parsed["auth_date"])
        user = json.loads(parsed["user"])
        telegram_id = int(user["id"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AuthError("init data user payload is invalid") from exc
    current = time.time() if now is None else now
    if auth_date > current + 60 or current - auth_date > max_age:
        raise AuthError("init data has expired")
    user["id"] = telegram_id
    return user


def issue_token(secret: str, telegram_id: int, role: str, *, ttl: int = 12 * 3600, now: float | None = None) -> str:
    if not secret:
        raise AuthError("Session secret is not configured")
    current = int(time.time() if now is None else now)
    payload = {"sub": telegram_id, "role": role, "exp": current + ttl}
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def read_token(secret: str, token: str, *, now: float | None = None) -> Session:
    if not secret or "." not in token:
        raise AuthError("Session is invalid")
    body, signature = token.rsplit(".", 1)
    expected = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise AuthError("Session signature is invalid")
    padded = body + "=" * ((4 - len(body) % 4) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
        telegram_id = int(payload["sub"])
        role = str(payload["role"])
        expires_at = int(payload["exp"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AuthError("Session payload is invalid") from exc
    if role not in {"admin", "client"}:
        raise AuthError("Session role is invalid")
    current = int(time.time() if now is None else now)
    if expires_at <= current:
        raise AuthError("Session has expired")
    return Session(telegram_id=telegram_id, role=role, expires_at=expires_at)


def http_auth_error(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=401, detail=str(exc))

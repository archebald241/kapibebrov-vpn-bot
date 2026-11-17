"""FastAPI entrypoint for the VPN Mini App."""

import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

import database
import sb_store
from api.auth import AuthError, http_auth_error, issue_token, validate_init_data
from api.dependencies import RateLimiter, enforce_rate
from api.routes import admin, client, servers
from api.runtime import build_manager
from api.settings import Settings, load_settings
from api.worker import EnforcementLoop
from services.clash_profile import render_profile
from services.policy import block_reason, protocol_included, subscription_userinfo
from services.telegram_notify import notify_pending_request
from singbox.generator import ConfigRejected, public_ws_material
from singbox.legacy import import_legacy_account

log = logging.getLogger(__name__)


class TelegramAuthBody(BaseModel):
    init_data: str


_SUB_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,80}$")


class _RedactSubscriptionPath(logging.Filter):
    """Drop the capability token from access logs. The path is the secret."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and args[2].startswith("/sub/"):
            record.args = (*args[:2], "/sub/<redacted>", *args[3:])
        return True


def _provision(settings: Settings, telegram_id: int, display_name: str | None, username: str | None):
    _account, created = sb_store.ensure_account(telegram_id, display_name=display_name, status="pending")
    if not created:
        return
    admin_id = min(settings.admin_ids) if settings.admin_ids else 0
    notify_pending_request(
        bot_token=settings.bot_token,
        admin_id=admin_id,
        telegram_id=telegram_id,
        display_name=display_name,
        username=username,
    )


def _subscription_yaml(settings: Settings, account: dict) -> str:
    now = datetime.now(timezone.utc)
    if not protocol_included(account, "vless", now):
        raise ValueError("VLESS is not available for this account")
    cfg = build_manager(settings).read()
    material = public_ws_material(cfg)
    uuid = account["vless_uuid"]
    nodes = [
        {
            "name": "Main",
            "host": settings.endpoint_host,
            "port": int(material["port"]),
            "uuid": uuid,
            "path": material["path"],
        }
    ]
    for server in sb_store.list_servers(ready_only=True):
        nodes.append(
            {
                "name": server["name"],
                "host": server["domain"],
                "port": 443,
                "uuid": uuid,
                "path": server["ws_path"],
            }
        )
    return render_profile(nodes=nodes)


def _hostname(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    parsed = urlparse(text if "://" in text else f"//{text}")
    return (parsed.hostname or "").lower()


def _request_hostname(request: Request) -> str:
    raw = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
    return _hostname(raw.split(",")[0])


def _origin_allowed(origin: str, request: Request, configured: str) -> bool:
    """Allow the configured panel and the host that actually served this request.

    A domain change updates nginx before MINIAPP_ORIGIN. The browser then sends
    the new Origin, and an exact string compare would reject the panel itself.
    """
    if not origin:
        return True
    if configured and origin.rstrip("/") == configured.rstrip("/"):
        return True
    origin_host = _hostname(origin)
    if not origin_host:
        return False
    allowed = {host for host in (_hostname(configured), _request_hostname(request)) if host}
    return origin_host in allowed


def create_app(settings: Settings) -> FastAPI:
    loop = EnforcementLoop(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.init()
        if settings.import_legacy:
            state = import_legacy_account(settings.config_path, min(settings.admin_ids))
            log.info("Legacy sing-box import result: %s", state)
        logging.getLogger("uvicorn.access").addFilter(_RedactSubscriptionPath())
        thread = None
        if settings.background:
            import threading

            thread = threading.Thread(target=loop.run, name="singbox-enforcement", daemon=True)
            thread.start()
        yield
        loop.stop()
        if thread:
            thread.join(timeout=3)

    app = FastAPI(title="VPN Mini App", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.limiter = RateLimiter()

    @app.middleware("http")
    async def origin_guard(request: Request, call_next):
        origin = request.headers.get("origin") or ""
        if not _origin_allowed(origin, request, settings.origin):
            return JSONResponse(status_code=403, content={"detail": "Origin is not allowed"})
        return await call_next(request)

    @app.exception_handler(ConfigRejected)
    async def rejected(_request: Request, exc: ConfigRejected):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/auth/telegram")
    def auth_telegram(body: TelegramAuthBody, request: Request):
        enforce_rate(request, "auth", 20)
        try:
            user = validate_init_data(body.init_data, settings.bot_token)
        except AuthError as exc:
            raise http_auth_error(exc) from exc
        telegram_id = int(user["id"])
        role = "admin" if telegram_id in settings.admin_ids else "client"
        try:
            token = issue_token(settings.session_secret, telegram_id, role)
        except AuthError as exc:
            raise http_auth_error(exc) from exc
        database.upsert_user(
            telegram_id,
            telegram_username=user.get("username"),
            telegram_first_name=user.get("first_name"),
        )
        display = (user.get("first_name") or user.get("username") or "").strip() or None
        _provision(settings, telegram_id, display, user.get("username"))
        return {
            "token": token,
            "role": role,
            "telegram_id": telegram_id,
            "expires_in": 12 * 3600,
            "endpoint_host": settings.endpoint_host,
        }

    @app.get("/sub/{token}")
    def subscription(token: str, request: Request):
        enforce_rate(request, "sub", 30)
        if not _SUB_TOKEN.fullmatch(token):
            raise HTTPException(status_code=404, detail="Subscription was not found")
        account = sb_store.get_account_by_sub_token(token)
        if not account or block_reason(account, datetime.now(timezone.utc)):
            raise HTTPException(status_code=404, detail="Subscription was not found")
        try:
            body = _subscription_yaml(settings, account)
        except ValueError:
            raise HTTPException(status_code=404, detail="Subscription was not found") from None
        return Response(
            content=body,
            media_type="text/yaml; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="vpn.yaml"',
                "Profile-Update-Interval": "12",
                "subscription-userinfo": subscription_userinfo(account),
                "Cache-Control": "no-store",
            },
        )

    app.include_router(client.router)
    app.include_router(admin.router)
    app.include_router(servers.router)
    return app


app = create_app(load_settings())

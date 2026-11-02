"""FastAPI entrypoint for the VPN Mini App."""

import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

import database
import sb_store
from api.auth import AuthError, http_auth_error, issue_token, validate_init_data
from api.dependencies import RateLimiter, enforce_rate
from api.routes import admin, awg, client
from api.runtime import build_manager, push_accounts
from api.settings import Settings, load_settings
from api.worker import EnforcementLoop
from services.clash_profile import render_profile
from services.policy import block_reason, protocol_included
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


def _provision(settings: Settings, telegram_id: int, display_name: str | None):
    _account, created = sb_store.ensure_account(telegram_id, display_name=display_name)
    if not created:
        return
    try:
        push_accounts(settings)
    except (ConfigRejected, RuntimeError):
        log.warning("New sing-box account was stored; the running config was not updated yet")


def _subscription_yaml(settings: Settings, account: dict) -> str:
    now = datetime.now(timezone.utc)
    cfg = build_manager(settings).read()
    material = public_ws_material(cfg)
    vless = None
    if protocol_included(account, "vless", now):
        vless = {
            "uuid": account["vless_uuid"],
            "port": int(material["port"]),
            "path": material["path"],
        }
    return render_profile(host=settings.endpoint_host, vless=vless)


def create_app(settings: Settings) -> FastAPI:
    loop = EnforcementLoop(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.init()
        if settings.import_legacy:
            state = import_legacy_account(settings.config_path, min(settings.admin_ids))
            log.info("Legacy sing-box import result: %s", state)
        try:
            from panel_client import PanelClient
            from services.awg import link_existing_clients

            linked = link_existing_clients(PanelClient())
            log.info(
                "Amnezia profiles linked: created=%s imported=%s unlinked=%s",
                linked["created"],
                linked["imported"],
                linked["unlinked"],
            )
        except Exception:
            log.exception("Amnezia profile link failed")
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
        origin = request.headers.get("origin")
        allowed = {settings.origin} if settings.origin else set()
        if origin and allowed and origin not in allowed:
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
        _provision(settings, telegram_id, display)
        return {
            "token": token,
            "role": role,
            "telegram_id": telegram_id,
            "expires_in": 12 * 3600,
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
                "Cache-Control": "no-store",
            },
        )

    app.include_router(client.router)
    app.include_router(awg.router)
    app.include_router(awg.admin_router)
    app.include_router(admin.router)
    return app


app = create_app(load_settings())

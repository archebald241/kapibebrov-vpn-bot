"""Admin routes. Authorization is enforced again on every call."""

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import sb_store
from api.dependencies import require_admin
from api.probes import probe_state
from api.presentation import build_client_state
from api.redact import redact, unredact
from api.runtime import build_manager, push_accounts
from services.host_metrics import series as host_series
from services.policy import format_ts, parse_ts
from services.reconcile import account_view, render_desired
from singbox.generator import ConfigRejected, canonical, inbound_users

router = APIRouter(prefix="/api/admin", tags=["admin"])

_GB = 1000**3


class AccountBody(BaseModel):
    telegram_id: int = Field(gt=0)
    display_name: str | None = Field(default=None, max_length=64)
    expires_at: str | None = None
    unlimited: bool = False
    traffic_limit_gb: float | None = Field(default=None, ge=0)
    traffic_period: str = "month"
    max_sessions: int | None = Field(default=None, ge=0, le=100)
    vless_enabled: bool = True
    hy2_enabled: bool = True


class AccountPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=64)
    status: str | None = None
    expires_at: str | None = None
    unlimited: bool = False
    traffic_limit_gb: float | None = Field(default=None, ge=0)
    traffic_unlimited: bool = False
    traffic_period: str | None = None
    max_sessions: int | None = Field(default=None, ge=0, le=100)
    sessions_unlimited: bool = False
    vless_enabled: bool | None = None
    hy2_enabled: bool | None = None


class ExtendBody(BaseModel):
    days: int | None = Field(default=None, ge=1, le=3650)
    expires_at: str | None = None
    unlimited: bool = False


class ResetBody(BaseModel):
    confirm_legacy: bool = False
    rotate_vless: bool = True
    rotate_hy2: bool = True


class DeleteBody(BaseModel):
    confirm_legacy: bool = False


class ConfigBody(BaseModel):
    config: dict
    confirm: bool = False


class RollbackBody(BaseModel):
    name: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_expiry(value: str | None, unlimited: bool) -> str | None:
    if unlimited:
        return None
    if value in {None, ""}:
        return None
    parsed = parse_ts(value if len(value) > 10 else f"{value} 00:00:00")
    if parsed is None:
        raise HTTPException(status_code=400, detail="Expiry date is invalid")
    return format_ts(parsed)


def _limit_bytes(gb: float | None) -> int | None:
    if gb is None:
        return None
    return int(round(gb * _GB))


def _audit(actor: int, action: str, target: int | None, detail: dict):
    sb_store.add_audit(actor, action, target, json.dumps(detail, sort_keys=True))


def _public_account(account: dict) -> dict:
    view = account_view(account, _now())
    ips = sb_store.active_source_ips(account["telegram_id"]).get(account["telegram_id"], set())
    view["active_sessions"] = len(ips)
    return view


def _push(request: Request, log_override: dict | None = None) -> dict:
    try:
        return push_accounts(request.app.state.settings, log_override=log_override)
    except ConfigRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/dashboard")
def dashboard(request: Request):
    require_admin(request)
    now = format_ts(_now())
    counts = sb_store.dashboard_counts(now)
    ips = sb_store.active_source_ips()
    counts["active_sessions"] = sum(len(values) for values in ips.values())
    counts["session_enforcement"] = "source_ip_poll"
    counts.update(probe_state.snapshot())
    return counts


@router.get("/users")
def users(request: Request):
    require_admin(request)
    return [_public_account(account) for account in sb_store.list_accounts()]


@router.post("/users")
def create_user(body: AccountBody, request: Request):
    admin = require_admin(request)
    if sb_store.get_account(body.telegram_id):
        raise HTTPException(status_code=409, detail="Account already exists")
    if body.traffic_period not in {"month", "total"}:
        raise HTTPException(status_code=400, detail="Traffic period is invalid")
    expires = _parse_expiry(body.expires_at, body.unlimited or body.expires_at in {None, ""})
    reset_at = None
    limit = _limit_bytes(body.traffic_limit_gb)
    if body.traffic_period == "month" and limit is not None:
        from services.policy import add_month

        reset_at = format_ts(add_month(_now()))
    account = sb_store.create_account(
        body.telegram_id,
        display_name=body.display_name,
        expires_at=expires,
        traffic_limit_bytes=limit,
        traffic_period=body.traffic_period,
        traffic_reset_at=reset_at,
        max_sessions=body.max_sessions,
        vless_enabled=body.vless_enabled,
        hy2_enabled=body.hy2_enabled,
    )
    _audit(admin.telegram_id, "create_user", body.telegram_id, {"vless": body.vless_enabled, "hy2": body.hy2_enabled})
    pushed = _push(request)
    return {"account": _with_secrets(account), "apply": pushed}


@router.get("/users/{telegram_id}")
def user_detail(telegram_id: int, request: Request):
    require_admin(request)
    account = _must(telegram_id)
    settings = request.app.state.settings
    state = build_client_state(
        account,
        build_manager(settings).read(),
        host=settings.endpoint_host,
        now=_now(),
        subscription_base=settings.origin,
    )
    state["legacy_preserved"] = bool(account.get("legacy_preserved"))
    return state


@router.get("/users/{telegram_id}/history")
def user_history(telegram_id: int, request: Request, limit: int = 10, offset: int = 0):
    require_admin(request)
    _must(telegram_id)
    if limit < 1 or limit > 50:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 50")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be >= 0")
    total = sb_store.count_session_events(telegram_id)
    return {
        "traffic": sb_store.list_samples(telegram_id),
        "connections": sb_store.list_session_events(telegram_id, limit=limit, offset=offset),
        "connections_total": total,
        "connections_limit": limit,
        "connections_offset": offset,
    }


@router.patch("/users/{telegram_id}")
def patch_user(telegram_id: int, body: AccountPatch, request: Request):
    admin = require_admin(request)
    _must(telegram_id)
    fields = {}
    if body.display_name is not None:
        fields["display_name"] = body.display_name
    if body.status is not None:
        if body.status not in {"active", "blocked"}:
            raise HTTPException(status_code=400, detail="Status is invalid")
        fields["status"] = body.status
    if body.unlimited:
        fields["expires_at"] = None
    elif body.expires_at is not None:
        fields["expires_at"] = _parse_expiry(body.expires_at, False)
    if body.traffic_unlimited:
        fields["traffic_limit_bytes"] = None
    elif body.traffic_limit_gb is not None:
        fields["traffic_limit_bytes"] = _limit_bytes(body.traffic_limit_gb)
    if body.traffic_period is not None:
        if body.traffic_period not in {"month", "total"}:
            raise HTTPException(status_code=400, detail="Traffic period is invalid")
        fields["traffic_period"] = body.traffic_period
    if body.sessions_unlimited:
        fields["max_sessions"] = None
    elif body.max_sessions is not None:
        fields["max_sessions"] = body.max_sessions
    if body.vless_enabled is not None:
        fields["vless_enabled"] = int(body.vless_enabled)
    if body.hy2_enabled is not None:
        fields["hy2_enabled"] = int(body.hy2_enabled)
    account = sb_store.update_account(telegram_id, **fields)
    _audit(admin.telegram_id, "update_user", telegram_id, {key: fields[key] for key in fields if key not in {"vless_uuid", "hy2_password"}})
    return {"account": _public_account(account), "apply": _push(request)}


@router.post("/users/{telegram_id}/block")
def block_user(telegram_id: int, request: Request):
    admin = require_admin(request)
    _must(telegram_id)
    account = sb_store.update_account(telegram_id, status="blocked")
    _audit(admin.telegram_id, "block_user", telegram_id, {})
    return {"account": _public_account(account), "apply": _push(request)}


@router.post("/users/{telegram_id}/unblock")
def unblock_user(telegram_id: int, request: Request):
    admin = require_admin(request)
    _must(telegram_id)
    account = sb_store.update_account(telegram_id, status="active")
    _audit(admin.telegram_id, "unblock_user", telegram_id, {})
    return {"account": _public_account(account), "apply": _push(request)}


@router.post("/users/{telegram_id}/extend")
def extend_user(telegram_id: int, body: ExtendBody, request: Request):
    admin = require_admin(request)
    account = _must(telegram_id)
    if body.unlimited:
        expires = None
    elif body.expires_at:
        expires = _parse_expiry(body.expires_at, False)
    elif body.days:
        start = parse_ts(account.get("expires_at")) or _now()
        if start < _now():
            start = _now()
        expires = format_ts(start + timedelta(days=body.days))
    else:
        raise HTTPException(status_code=400, detail="Extension needs days, a date, or unlimited")
    account = sb_store.update_account(telegram_id, expires_at=expires, status="active")
    _audit(admin.telegram_id, "extend_user", telegram_id, {"unlimited": expires is None})
    return {"account": _public_account(account), "apply": _push(request)}


@router.post("/users/{telegram_id}/reset-credentials")
def reset_credentials(telegram_id: int, body: ResetBody, request: Request):
    admin = require_admin(request)
    account = _must(telegram_id)
    if account.get("legacy_preserved") and not body.confirm_legacy:
        raise HTTPException(status_code=409, detail="Legacy credentials require confirm_legacy")
    if not body.rotate_vless and not body.rotate_hy2:
        raise HTTPException(status_code=400, detail="Nothing to rotate")
    import secrets
    import uuid

    fields = {"legacy_preserved": 0}
    if body.rotate_vless:
        fields["vless_uuid"] = str(uuid.uuid4())
    if body.rotate_hy2:
        fields["hy2_password"] = secrets.token_urlsafe(24)
    account = sb_store.update_account(telegram_id, **fields)
    _audit(
        admin.telegram_id,
        "reset_credentials",
        telegram_id,
        {"vless": body.rotate_vless, "hy2": body.rotate_hy2},
    )
    return {"account": _with_secrets(account), "apply": _push(request)}


@router.delete("/users/{telegram_id}")
def delete_user(telegram_id: int, request: Request):
    admin = require_admin(request)
    body = DeleteBody()
    return _delete(telegram_id, body, admin, request)


@router.post("/users/{telegram_id}/delete")
def delete_user_confirmed(telegram_id: int, body: DeleteBody, request: Request):
    admin = require_admin(request)
    return _delete(telegram_id, body, admin, request)


@router.get("/server")
def server(request: Request):
    require_admin(request)
    settings = request.app.state.settings
    manager = build_manager(settings)
    cfg = manager.read()
    inbounds = []
    for inbound in cfg.get("inbounds") or []:
        tls = inbound.get("tls") or {}
        inbounds.append(
            {
                "tag": inbound.get("tag"),
                "type": inbound.get("type"),
                "listen": inbound.get("listen"),
                "port": inbound.get("listen_port"),
                "server_name": tls.get("server_name"),
                "users": len(inbound.get("users") or []),
            }
        )
    return {
        "apply_enabled": settings.apply_enabled,
        "clash_api": settings.clash_controller,
        "inbounds": inbounds,
        "backups": manager.list_backups(),
        "session_note": (
            "Лимит сессий закрывает лишние source IP через Clash API. "
            "Это не отказ на рукопожатии."
        ),
    }


@router.get("/server/config")
def server_config(request: Request):
    require_admin(request)
    cfg = build_manager(request.app.state.settings).read()
    return {"config": redact(cfg)}


@router.post("/server/config")
def apply_server_config(body: ConfigBody, request: Request):
    admin = require_admin(request)
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm is required")
    settings = request.app.state.settings
    manager = build_manager(settings)
    current = manager.read()
    restored = unredact(body.config, current)
    try:
        desired = render_desired(
            current,
            clash_controller=settings.clash_controller,
            clash_secret=settings.clash_api_secret,
        )
    except ConfigRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if _user_canonical(restored) != _user_canonical(desired):
        raise HTTPException(
            status_code=400,
            detail="User list is managed from accounts and does not match the database",
        )
    log_override = restored.get("log") if isinstance(restored.get("log"), dict) else None
    _audit(admin.telegram_id, "apply_config", None, {"log": True})
    return _push(request, log_override=log_override)


@router.post("/server/rollback")
def rollback(body: RollbackBody, request: Request):
    admin = require_admin(request)
    manager = build_manager(request.app.state.settings)
    try:
        result = manager.restore_backup(body.name)
    except ConfigRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    _audit(admin.telegram_id, "rollback", None, {"backup": body.name, "changed": result.changed})
    return {"changed": result.changed, "restarted": result.restarted, "backup": body.name}


@router.post("/server/sync")
def sync(request: Request):
    admin = require_admin(request)
    _audit(admin.telegram_id, "sync", None, {})
    return _push(request)


@router.get("/host")
def host_metrics(request: Request):
    require_admin(request)
    return host_series.snapshot()


@router.get("/audit")
def audit(request: Request):
    require_admin(request)
    return sb_store.list_audit()


def _must(telegram_id: int) -> dict:
    account = sb_store.get_account(telegram_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account was not found")
    return account


def _with_secrets(account: dict) -> dict:
    view = _public_account(account)
    view["vless_uuid"] = account.get("vless_uuid")
    view["hy2_password"] = account.get("hy2_password")
    return view


def _delete(telegram_id: int, body: DeleteBody, admin, request: Request):
    account = _must(telegram_id)
    if account.get("legacy_preserved") and not body.confirm_legacy:
        raise HTTPException(status_code=409, detail="Legacy account requires confirm_legacy")
    sb_store.delete_account(telegram_id)
    _audit(admin.telegram_id, "delete_user", telegram_id, {"legacy": bool(account.get("legacy_preserved"))})
    return {"deleted": True, "apply": _push(request)}


def _user_canonical(cfg: dict) -> str:
    return canonical(
        {
            "vless": inbound_users(cfg, "vless-ws"),
        }
    )

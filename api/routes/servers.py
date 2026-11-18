"""Admin CRUD and bootstrap for thin daughter VPN servers."""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
from ipaddress import ip_address

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import sb_store
from api.dependencies import require_admin
from api.runtime import active_vless_users, push_accounts
from services.daughter_bootstrap import BootstrapError, bootstrap_server
from services.daughter_sync import sync_server_users
from services.secrets_crypto import encrypt_secret

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/servers", tags=["servers"])

_DOMAIN = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)


class ServerCreateBody(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    ip: str = Field(min_length=7, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    domain: str = Field(min_length=3, max_length=253)


class ServerPatchBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    domain: str | None = Field(default=None, min_length=3, max_length=253)
    password: str | None = Field(default=None, min_length=1, max_length=256)


class ConfirmBody(BaseModel):
    confirm: bool = False


def _audit(actor: int, action: str, detail: dict):
    sb_store.add_audit(actor, action, None, json.dumps(detail, sort_keys=True))


def _validate_ip(value: str) -> str:
    text = value.strip()
    try:
        parsed = ip_address(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="IP address is invalid") from exc
    if parsed.is_loopback or parsed.is_unspecified or parsed.is_multicast:
        raise HTTPException(status_code=400, detail="IP address is not usable")
    return str(parsed)


def _validate_domain(value: str) -> str:
    domain = value.strip().lower().rstrip(".")
    if not _DOMAIN.fullmatch(domain):
        raise HTTPException(status_code=400, detail="Domain is invalid")
    return domain


def _must(server_id: int) -> dict:
    server = sb_store.get_server(server_id)
    if not server:
        raise HTTPException(status_code=404, detail="Server was not found")
    return server


@router.get("")
def list_servers(request: Request):
    require_admin(request)
    return {"servers": sb_store.list_servers()}


@router.post("")
def create_server(body: ServerCreateBody, request: Request):
    admin = require_admin(request)
    settings = request.app.state.settings
    ip = _validate_ip(body.ip)
    domain = _validate_domain(body.domain)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    try:
        server = sb_store.create_server(
            name=name,
            ip=ip,
            domain=domain,
            ssh_password_enc=encrypt_secret(settings.session_secret, body.password),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="IP or WebSocket path already exists") from exc
    _audit(admin.telegram_id, "server_create", {"id": server["id"], "ip": ip, "domain": domain, "name": name})
    return {"server": server}


@router.get("/{server_id}")
def get_server(server_id: int, request: Request):
    require_admin(request)
    return {"server": _must(server_id)}


@router.patch("/{server_id}")
def patch_server(server_id: int, body: ServerPatchBody, request: Request):
    admin = require_admin(request)
    settings = request.app.state.settings
    _must(server_id)
    fields: dict = {}
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(status_code=400, detail="Name is required")
        fields["name"] = name
    if body.domain is not None:
        fields["domain"] = _validate_domain(body.domain)
    if body.password is not None:
        fields["ssh_password_enc"] = encrypt_secret(settings.session_secret, body.password)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")
    server = sb_store.update_server(server_id, **fields)
    _audit(
        admin.telegram_id,
        "server_patch",
        {
            "id": server_id,
            "name": "name" in fields,
            "domain": "domain" in fields,
            "password": "ssh_password_enc" in fields,
        },
    )
    return {"server": server}


def _run_bootstrap(server_id: int, session_secret: str):
    try:
        bootstrap_server(server_id, session_secret)
        # Push UUID list immediately. Prefer a direct single-server sync so a
        # held local apply cannot skip this daughter.
        from api.settings import load_settings

        settings = load_settings()
        try:
            push_accounts(settings)
        except Exception:  # noqa: BLE001
            log.exception("Post-bootstrap push_accounts failed for server %s", server_id)
        try:
            row = sb_store.get_server_raw(server_id)
            if row is None:
                raise RuntimeError("server row missing after bootstrap")
            result = sync_server_users(
                row,
                active_vless_users(),
                session_secret=session_secret,
            )
            log.info("Post-bootstrap forced sync for server %s: %s", server_id, result)
        except Exception:  # noqa: BLE001
            log.exception("Post-bootstrap forced daughter sync failed for server %s", server_id)
            sb_store.update_server(server_id, reachability="offline")
    except BootstrapError as exc:
        log.warning("Bootstrap failed for server %s: %s", server_id, exc)
    except Exception:  # noqa: BLE001
        log.exception("Bootstrap thread crashed for server %s", server_id)


@router.post("/{server_id}/bootstrap")
def start_bootstrap(server_id: int, body: ConfirmBody, request: Request):
    admin = require_admin(request)
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm is required")
    _must(server_id)
    settings = request.app.state.settings
    claimed = sb_store.claim_bootstrap(server_id)
    if claimed is None:
        current = _must(server_id)
        if current["bootstrap_status"] == "running":
            raise HTTPException(status_code=409, detail="Bootstrap is already running")
        raise HTTPException(status_code=404, detail="Server was not found")
    _audit(admin.telegram_id, "server_bootstrap", {"id": server_id, "ip": claimed["ip"]})
    thread = threading.Thread(
        target=_run_bootstrap,
        args=(server_id, settings.session_secret),
        name=f"daughter-bootstrap-{server_id}",
        daemon=True,
    )
    thread.start()
    return {"server": sb_store.get_server(server_id)}


def _delete(server_id: int, body: ConfirmBody, admin, request: Request):
    if not body.confirm:
        raise HTTPException(status_code=400, detail="confirm is required")
    server = _must(server_id)
    if server["bootstrap_status"] == "running":
        raise HTTPException(status_code=409, detail="Cannot delete while bootstrap is running")
    sb_store.delete_server(server_id)
    _audit(admin.telegram_id, "server_delete", {"id": server_id, "ip": server["ip"], "domain": server["domain"]})
    return {"deleted": True}


@router.delete("/{server_id}")
def delete_server(server_id: int, body: ConfirmBody, request: Request):
    admin = require_admin(request)
    return _delete(server_id, body, admin, request)


@router.post("/{server_id}/delete")
def delete_server_confirmed(server_id: int, body: ConfirmBody, request: Request):
    admin = require_admin(request)
    return _delete(server_id, body, admin, request)

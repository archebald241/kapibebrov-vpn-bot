"""Pure helpers for sing-box config rendering. They never touch the live file."""

import copy
import json
import re
from typing import Any

REQUIRED_TAGS = {"vless-ws": "vless"}
VLESS_TAG = "vless-ws"
PUBLIC_PORT = 443
ALLOWED_TOP_LEVEL = {"log", "inbounds", "outbounds", "experimental", "route"}
_USER_TAG = re.compile(r"^tg-[0-9]{1,20}$")


class ConfigRejected(Exception):
    """Raised when a rendered config would change protected server settings."""


def canonical(cfg: dict) -> str:
    return json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def immutable_snapshot(cfg: dict) -> dict:
    inbounds = []
    for inbound in cfg.get("inbounds") or []:
        transport = inbound.get("transport") or {}
        inbounds.append(
            {
                "type": inbound.get("type"),
                "tag": inbound.get("tag"),
                "listen": inbound.get("listen"),
                "listen_port": inbound.get("listen_port"),
                "transport_type": transport.get("type"),
                "transport_path": transport.get("path"),
            }
        )
    direct = next(
        (
            item
            for item in cfg.get("outbounds") or []
            if item.get("tag") == "direct"
        ),
        {},
    )
    return {
        "inbounds": inbounds,
        "direct_outbound": {"type": direct.get("type"), "tag": direct.get("tag")},
    }


def assert_structure(cfg: dict):
    extra = set(cfg) - ALLOWED_TOP_LEVEL
    if extra:
        raise ConfigRejected(f"Unexpected top-level keys: {sorted(extra)}")
    found = set()
    for inbound in cfg.get("inbounds") or []:
        tag = inbound.get("tag")
        if tag in REQUIRED_TAGS:
            if inbound.get("type") != REQUIRED_TAGS[tag]:
                raise ConfigRejected(f"Inbound {tag} changed type")
            found.add(tag)
    if found != set(REQUIRED_TAGS):
        raise ConfigRejected("Required inbounds are missing")
    outbounds = cfg.get("outbounds") or []
    if not any(item.get("type") == "direct" and item.get("tag") == "direct" for item in outbounds):
        raise ConfigRejected("Direct outbound is missing")


def assert_immutable(current: dict, proposed: dict):
    assert_structure(current)
    assert_structure(proposed)
    if immutable_snapshot(current) != immutable_snapshot(proposed):
        raise ConfigRejected("Protected sing-box settings differ from the running config")


def clash_api_block(controller: str, secret: str) -> dict[str, Any]:
    if not controller or not secret:
        raise ConfigRejected("Clash API controller and secret are required")
    if not controller.startswith("127.0.0.1:"):
        raise ConfigRejected("Clash API must listen on localhost")
    return {"external_controller": controller, "secret": secret}


def render_config(
    base: dict,
    vless_users: list[dict],
    *,
    clash_controller: str,
    clash_secret: str,
    allow_empty_users: bool,
    log_override: dict | None = None,
) -> dict:
    """Copy the live config and replace only users plus the local Clash API block."""
    if not allow_empty_users and not vless_users:
        raise ConfigRejected("Refusing to remove every sing-box user")
    proposed = copy.deepcopy(base)
    if log_override is not None:
        proposed["log"] = copy.deepcopy(log_override)
    found = set()
    for inbound in proposed.get("inbounds") or []:
        tag = inbound.get("tag")
        if tag == VLESS_TAG:
            inbound["users"] = copy.deepcopy(vless_users)
            found.add(tag)
    if found != set(REQUIRED_TAGS):
        raise ConfigRejected("Required inbounds are missing")
    proposed["experimental"] = {
        "clash_api": clash_api_block(clash_controller, clash_secret)
    }
    # sing-box 1.13 Clash API does not emit the authenticated user. A direct
    # outbound per user makes the outbound tag visible on /connections chains.
    direct = next(
        (
            item
            for item in proposed.get("outbounds") or []
            if item.get("type") == "direct" and item.get("tag") == "direct"
        ),
        None,
    )
    if direct is None:
        raise ConfigRejected("Direct outbound is missing")
    names: list[str] = []
    for user in vless_users:
        name = str(user.get("name") or "")
        if not _USER_TAG.fullmatch(name):
            raise ConfigRejected("User name cannot be used as an outbound tag")
        if name not in names:
            names.append(name)
    proposed["outbounds"] = [copy.deepcopy(direct), *[{"type": "direct", "tag": name} for name in names]]
    proposed["route"] = {
        "rules": [
            {"auth_user": [name], "action": "route", "outbound": name}
            for name in names
        ],
        "final": "direct",
    }
    assert_immutable(base, proposed)
    for user in vless_users:
        if user.get("flow") or not user.get("uuid") or not user.get("name"):
            raise ConfigRejected("VLESS user must have name and uuid and must not set flow")
    return proposed


def users_from_accounts(accounts: list[dict], include) -> list[dict]:
    vless_users = []
    for account in sorted(accounts, key=lambda item: (not item.get("legacy_preserved"), item["telegram_id"])):
        name = account["clash_name"]
        if include(account, "vless"):
            vless_users.append({"name": name, "uuid": account["vless_uuid"]})
    return vless_users


def inbound_users(cfg: dict, tag: str) -> list[dict]:
    for inbound in cfg.get("inbounds") or []:
        if inbound.get("tag") == tag:
            return list(inbound.get("users") or [])
    return []


def public_ws_material(cfg: dict) -> dict:
    """Client-facing WebSocket parameters. The listen port stays on localhost."""
    for inbound in cfg.get("inbounds") or []:
        if inbound.get("tag") != VLESS_TAG:
            continue
        transport = inbound.get("transport") or {}
        path = str(transport.get("path") or "")
        if transport.get("type") != "ws" or not path.startswith("/"):
            raise ConfigRejected("VLESS WebSocket path is missing")
        if inbound.get("listen") not in {"127.0.0.1", "::1"}:
            raise ConfigRejected("VLESS WebSocket must listen on localhost")
        return {"path": path, "port": PUBLIC_PORT}
    raise ConfigRejected("VLESS inbound is missing")

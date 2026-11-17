"""Push the shared VLESS user list onto bootstrapped daughter nodes over SSH."""

from __future__ import annotations

import copy
import json
import logging
from typing import Any

import sb_store
from services.remote_ssh import RemoteSSHError, run, ssh_session, write_file
from services.secrets_crypto import decrypt_secret
from singbox.generator import VLESS_TAG, canonical

log = logging.getLogger(__name__)


def _set_remote_users(cfg: dict, vless_users: list[dict]) -> dict:
    proposed = copy.deepcopy(cfg)
    found = False
    for inbound in proposed.get("inbounds") or []:
        if inbound.get("tag") == VLESS_TAG:
            inbound["users"] = copy.deepcopy(vless_users)
            found = True
    if not found:
        raise RemoteSSHError("Remote config is missing the vless-ws inbound")
    # Keep per-user direct outbounds in sync with the main render_config shape.
    direct = next(
        (
            item
            for item in proposed.get("outbounds") or []
            if item.get("type") == "direct" and item.get("tag") == "direct"
        ),
        {"type": "direct", "tag": "direct"},
    )
    names: list[str] = []
    for user in vless_users:
        name = str(user.get("name") or "")
        if name and name not in names:
            names.append(name)
    proposed["outbounds"] = [copy.deepcopy(direct), *[{"type": "direct", "tag": name} for name in names]]
    proposed["route"] = {
        "rules": [{"auth_user": [name], "action": "route", "outbound": name} for name in names],
        "final": "direct",
    }
    return proposed


def sync_server_users(
    server: dict,
    vless_users: list[dict],
    *,
    session_secret: str,
) -> dict[str, Any]:
    password = decrypt_secret(session_secret, server["ssh_password_enc"])
    with ssh_session(host=server["ip"], password=password, timeout=20) as client:
        raw = run(client, "cat /etc/sing-box/config.json", timeout=30).stdout
        try:
            current = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RemoteSSHError("Remote sing-box config is not valid JSON") from exc
        proposed = _set_remote_users(current, vless_users)
        if canonical(current) == canonical(proposed):
            sb_store.update_server(
                int(server["id"]),
                reachability="connected",
                last_sync_at=sb_store.utcnow_str(),
            )
            return {"server_id": server["id"], "changed": False, "ok": True}
        write_file(client, "/etc/sing-box/config.json", json.dumps(proposed, indent=2) + "\n", mode=0o600)
        run(client, "sing-box check -c /etc/sing-box/config.json", timeout=30)
        run(client, "systemctl restart sing-box", timeout=60)
        sb_store.update_server(
            int(server["id"]),
            reachability="connected",
            last_sync_at=sb_store.utcnow_str(),
        )
        return {"server_id": server["id"], "changed": True, "ok": True}


def sync_all_ready(vless_users: list[dict], *, session_secret: str) -> list[dict]:
    results: list[dict] = []
    for server in sb_store.list_servers_raw(ready_only=True):
        try:
            results.append(sync_server_users(server, vless_users, session_secret=session_secret))
        except (RemoteSSHError, RuntimeError) as exc:
            log.warning("Daughter sync failed for server %s: %s", server.get("id"), exc)
            sb_store.update_server(int(server["id"]), reachability="offline")
            results.append({"server_id": server["id"], "changed": False, "ok": False, "error": str(exc)})
    return results

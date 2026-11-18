"""Client-facing account projection. Secrets are omitted when access is closed."""

from datetime import datetime

import sb_store
from services.links import client_outbounds, vless_link
from services.policy import protocol_included
from services.reconcile import account_view
from singbox.generator import public_ws_material

SESSION_NOTE = (
    "Сессии — это разные клиентские IP, которые sing-box видит через X-Forwarded-For "
    "(nginx восстанавливает адрес из Cloudflare). "
    "Лимит не отклоняет рукопожатие: лишний адрес закрывается на следующем опросе. "
    "Два устройства за одним NAT выглядят как одно, а смена IP мобильной сети — как новая сессия."
)


def _subscription_nodes(account: dict, cfg: dict, *, host: str) -> list[dict]:
    material = public_ws_material(cfg)
    nodes = [
        {
            "name": "Main",
            "host": host,
            "port": int(material["port"]),
            "path": material["path"],
        }
    ]
    for server in sb_store.list_servers(ready_only=True):
        nodes.append(
            {
                "name": server["name"],
                "host": server["domain"],
                "port": 443,
                "path": server["ws_path"],
            }
        )
    return nodes


def build_client_state(account: dict, cfg: dict, *, host: str, now: datetime, subscription_base: str = "") -> dict:
    view = account_view(account, now)
    ips = sb_store.active_source_ips(account["telegram_id"]).get(account["telegram_id"], set())
    view["active_sessions"] = len(ips)
    view["session_enforcement"] = "source_ip_poll"
    view["session_note"] = SESSION_NOTE
    material = public_ws_material(cfg)
    vless_open = protocol_included(account, "vless", now)
    vless_payload = None
    vless_value = None
    nodes = _subscription_nodes(account, cfg, host=host) if vless_open else []
    if vless_open:
        vless_value = vless_link(
            uuid=account["vless_uuid"],
            host=host,
            port=int(material["port"]),
            path=material["path"],
            name=account["clash_name"],
        )
        vless_payload = {
            "uuid": account["vless_uuid"],
            "port": int(material["port"]),
            "path": material["path"],
        }
    view["nodes"] = [
        {
            "name": node["name"],
            "host": node["host"],
            "port": node["port"],
            "path": node["path"],
        }
        for node in nodes
    ]
    view["protocols"] = [
        {
            "id": "vless",
            "title": "VLESS",
            "enabled": bool(account.get("vless_enabled")),
            "available": vless_open,
            "server": host if vless_open else None,
            "port": int(material["port"]) if vless_open else None,
            "link": vless_value,
            "uuid": account["vless_uuid"] if vless_open else None,
            "network": "ws" if vless_open else None,
            "path": material["path"] if vless_open else None,
            "server_name": host if vless_open else None,
        }
    ]
    view["client_config"] = client_outbounds(host=host, vless=vless_payload)
    token = account.get("sub_token") or ""
    base = subscription_base.rstrip("/")
    view["clash_subscription"] = f"{base}/sub/{token}" if base and token and vless_open else None
    return view

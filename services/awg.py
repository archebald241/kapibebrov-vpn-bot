"""AmneziaWG configs owned by one Telegram user. The panel client is injected."""

import re

import sb_store
from database import (
    add_config,
    delete_config,
    get_config,
    get_config_by_client_id,
    get_user,
    list_configs,
    next_slot,
    set_limit_disabled,
    set_user_limit,
    upsert_user,
)
from limit_service import reconcile_user_limit

_TELEGRAM_ID = re.compile(r"\((\d{5,20})\)")
_SLOT = re.compile(r"#(\d+)\s*$")


class AwgError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _view(config: dict, client: dict | None, panel) -> dict:
    limited = bool(config.get("limit_disabled"))
    enabled = bool(client and client.get("enabled"))
    online = bool(client and not limited and enabled and panel.is_client_online(client))
    if limited:
        state = "limited"
    elif not enabled:
        state = "disabled"
    elif online:
        state = "online"
    else:
        state = "offline"
    return {
        "id": config["id"],
        "slot": config["slot"],
        "name": config.get("client_name") or "",
        "state": state,
        "address": client.get("address") if client else None,
    }


def parse_client_name(name: str) -> tuple[int | None, int | None]:
    """Read the Telegram id and slot written by the bot into the panel name."""
    id_match = _TELEGRAM_ID.search(name or "")
    slot_match = _SLOT.search(name or "")
    telegram_id = int(id_match.group(1)) if id_match else None
    slot = int(slot_match.group(1)) if slot_match else None
    return telegram_id, slot


def _ensure_profile(telegram_id: int) -> bool:
    """Create the panel profile when Amnezia already belongs to this Telegram id."""
    user = get_user(telegram_id)
    if not user:
        upsert_user(telegram_id)
        user = get_user(telegram_id)
    if sb_store.get_account(telegram_id):
        return False
    display = (user or {}).get("telegram_first_name") or (user or {}).get("telegram_username")
    sb_store.create_account(telegram_id, display_name=display)
    return True


def _import_client(telegram_id: int, client: dict, slot: int | None) -> bool:
    if get_config_by_client_id(client["id"]):
        return False
    used = {item["slot"] for item in list_configs(telegram_id)}
    chosen = slot if slot and slot not in used else next_slot(telegram_id)
    add_config(
        telegram_id,
        client["id"],
        client.get("name") or f"awg-{chosen}",
        chosen,
        public_key=client.get("publicKey"),
    )
    user = get_user(telegram_id)
    count = len(list_configs(telegram_id))
    if user and count > user["max_configs"]:
        set_user_limit(telegram_id, count)
    return True


def link_existing_clients(panel) -> dict:
    """Attach every named Amnezia client to its Telegram profile.

    Clients whose names have no Telegram id stay unlinked for an admin to assign.
    Existing peers are not disabled.
    """
    created = 0
    imported = 0
    unlinked = 0
    for client in panel.list_clients():
        telegram_id, slot = parse_client_name(client.get("name") or "")
        if telegram_id is None:
            if not get_config_by_client_id(client.get("id")):
                unlinked += 1
            continue
        if _ensure_profile(telegram_id):
            created += 1
        if _import_client(telegram_id, client, slot):
            imported += 1
    for config in _all_configs():
        if _ensure_profile(config["telegram_id"]):
            created += 1
    return {"created": created, "imported": imported, "unlinked": unlinked}


def _all_configs() -> list[dict]:
    from database import _connect

    con = _connect()
    rows = con.execute("SELECT telegram_id, client_id FROM configs").fetchall()
    con.close()
    return [dict(row) for row in rows]


def list_unlinked(panel) -> list[dict]:
    linked = {row["client_id"] for row in _all_configs()}
    items = []
    for client in panel.list_clients():
        if client.get("id") in linked:
            continue
        items.append(
            {
                "client_id": client.get("id"),
                "name": client.get("name") or "",
                "enabled": bool(client.get("enabled")),
            }
        )
    return items


def assign_client(telegram_id: int, client_id: str, panel) -> dict:
    if get_config_by_client_id(client_id):
        raise AwgError(409, "AmneziaWG config is already linked")
    client = panel.find_client_by_id(client_id)
    if not client:
        raise AwgError(404, "AmneziaWG client was not found")
    _ensure_profile(telegram_id)
    _import_client(telegram_id, client, None)
    return list_owned(telegram_id, panel)


def set_max_configs(telegram_id: int, max_configs: int, panel) -> dict:
    if not 0 <= max_configs <= 1000:
        raise AwgError(400, "Config limit is invalid")
    if not get_user(telegram_id):
        raise AwgError(404, "User was not found")
    set_user_limit(telegram_id, max_configs)
    reconcile_user_limit(telegram_id, panel)
    return list_owned(telegram_id, panel)


def set_enabled(telegram_id: int, config_id: int, enabled: bool, panel) -> dict:
    config = get_config(config_id, telegram_id)
    if not config:
        raise AwgError(404, "AmneziaWG config was not found")
    try:
        if enabled:
            panel.enable_client(config["client_id"])
            set_limit_disabled(config["client_id"], False)
        else:
            panel.disable_client(config["client_id"])
    except Exception as exc:
        raise AwgError(502, "AmneziaWG panel request failed") from exc
    return list_owned(telegram_id, panel)


def list_owned(telegram_id: int, panel) -> dict:
    user = get_user(telegram_id)
    if not user:
        upsert_user(telegram_id)
        user = get_user(telegram_id)
    clients = {item["id"]: item for item in panel.list_clients()}
    configs = [_view(config, clients.get(config["client_id"]), panel) for config in list_configs(telegram_id)]
    return {
        "configs": configs,
        "used": len(configs),
        "max_configs": user["max_configs"],
    }


def _client_name(user: dict, slot: int) -> str:
    username = user.get("telegram_username")
    label = f"@{username}" if username else ((user.get("telegram_first_name") or "").strip() or "user")
    return f"{label} ({user['telegram_id']}) #{slot}"[:64]


def create_owned(telegram_id: int, panel) -> dict:
    user = get_user(telegram_id)
    if not user:
        upsert_user(telegram_id)
        user = get_user(telegram_id)
    configs = list_configs(telegram_id)
    if len(configs) >= user["max_configs"]:
        raise AwgError(409, "AmneziaWG config limit is reached")
    slot = next_slot(telegram_id)
    name = _client_name(user, slot)
    client = None
    try:
        client = panel.create_client(name)
        add_config(
            telegram_id,
            client["id"],
            name,
            slot,
            public_key=client.get("publicKey"),
        )
        reconcile_user_limit(telegram_id, panel)
    except AwgError:
        raise
    except Exception as exc:
        if client and client.get("id"):
            try:
                panel.delete_client(client["id"])
            except Exception:
                pass
        raise AwgError(502, "AmneziaWG panel request failed") from exc
    stored = next(item for item in list_configs(telegram_id) if item["slot"] == slot)
    if stored["limit_disabled"]:
        raise AwgError(409, "AmneziaWG config was created but the limit disabled it")
    text = panel.get_configuration(stored["client_id"])
    return {**_view(stored, client, panel), "filename": f"wg{slot}.conf", "config": text}


def configuration_owned(telegram_id: int, config_id: int, panel) -> dict:
    config = get_config(config_id, telegram_id)
    if not config:
        raise AwgError(404, "AmneziaWG config was not found")
    if config["limit_disabled"]:
        raise AwgError(409, "AmneziaWG config is disabled by the limit")
    try:
        text = panel.get_configuration(config["client_id"])
    except Exception as exc:
        raise AwgError(502, "AmneziaWG panel request failed") from exc
    return {"filename": f"wg{config['slot']}.conf", "config": text, "slot": config["slot"]}


def delete_owned(telegram_id: int, config_id: int, panel) -> None:
    config = get_config(config_id, telegram_id)
    if not config:
        raise AwgError(404, "AmneziaWG config was not found")
    try:
        panel.delete_client(config["client_id"])
    except Exception as exc:
        raise AwgError(502, "AmneziaWG panel request failed") from exc
    delete_config(config_id, telegram_id)
    reconcile_user_limit(telegram_id, panel)

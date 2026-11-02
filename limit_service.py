import logging

from database import (
    get_peer_state,
    get_user,
    list_configs,
    set_limit_disabled,
)

log = logging.getLogger(__name__)


def reconcile_user_limit(telegram_id: int, panel) -> dict:
    """Keep the oldest N configs enabled and limit-disable the rest."""
    user = get_user(telegram_id)
    if not user:
        raise KeyError(f"Unknown Telegram user: {telegram_id}")

    configs = list_configs(telegram_id)
    max_configs = user["max_configs"]
    enabled_ids = []
    disabled_ids = []

    for index, config in enumerate(configs):
        should_be_active = index < max_configs
        client_id = config["client_id"]
        client = panel.find_client_by_id(client_id)

        if should_be_active:
            if config["limit_disabled"]:
                state = get_peer_state(client_id)
                monitor_blocked = bool(state and state["monitor_disabled"])
                if client and not monitor_blocked and not client.get("enabled", False):
                    panel.enable_client(client_id)
                set_limit_disabled(client_id, False)
            enabled_ids.append(config["id"])
        else:
            if not config["limit_disabled"]:
                if client and client.get("enabled", False):
                    panel.disable_client(client_id)
                set_limit_disabled(client_id, True)
            disabled_ids.append(config["id"])

    return {
        "max_configs": max_configs,
        "enabled_ids": enabled_ids,
        "disabled_ids": disabled_ids,
    }

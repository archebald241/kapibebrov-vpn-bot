import logging
import subprocess
import time

from config import (
    ENDPOINT_WINDOW_SECONDS,
    MONITOR_INTERVAL,
    PEER_BLOCK_SECONDS,
    VPN_CONTAINER,
)
from database import (
    clear_monitor_block,
    get_config_by_client_id,
    get_config_by_public_key,
    get_peer_state,
    list_monitor_blocks,
    save_peer_observation,
    set_monitor_block,
    update_config_panel_data,
    utc_timestamp,
)
from panel_client import PanelClient

log = logging.getLogger(__name__)


def parse_endpoints(output: str) -> dict[str, str]:
    endpoints = {}
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and parts[1] not in {"", "(none)"}:
            endpoints[parts[0]] = parts[1]
    return endpoints


def read_endpoints() -> dict[str, str]:
    result = subprocess.run(
        ["docker", "exec", VPN_CONTAINER, "wg", "show", "wg0", "endpoints"],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    return parse_endpoints(result.stdout)


def restore_expired_blocks(panel: PanelClient, now: float):
    for state in list_monitor_blocks():
        blocked_until = state["blocked_until"] or 0
        if blocked_until > now:
            continue

        config = get_config_by_client_id(state["client_id"])
        try:
            if config and not config["limit_disabled"]:
                client = panel.find_client_by_id(state["client_id"])
                if client and not client.get("enabled", False):
                    panel.enable_client(state["client_id"])
            clear_monitor_block(state["client_id"])
            log.info("Peer %s restored after temporary block", state["client_id"])
        except Exception:
            log.exception("Failed to restore peer %s", state["client_id"])


def process_endpoint(
    panel: PanelClient,
    clients_by_key: dict[str, dict],
    public_key: str,
    endpoint: str,
    now: float,
):
    client = clients_by_key.get(public_key)
    if not client:
        return

    config = get_config_by_public_key(public_key)
    if not config:
        return
    if config["limit_disabled"]:
        return

    state = get_peer_state(config["client_id"])
    if state and state["monitor_disabled"]:
        return

    previous_endpoint = state["last_endpoint"] if state else None
    previous_seen = state["last_seen_at"] if state else None
    switched_recently = (
        previous_endpoint
        and previous_endpoint != endpoint
        and previous_seen is not None
        and now - previous_seen <= ENDPOINT_WINDOW_SECONDS
    )

    if switched_recently:
        blocked_until = now + PEER_BLOCK_SECONDS
        panel.disable_client(config["client_id"])
        set_monitor_block(config["client_id"], blocked_until)
        log.warning(
            "Peer %s switched endpoint %s -> %s; blocked for %.1f seconds",
            config["client_id"],
            previous_endpoint,
            endpoint,
            PEER_BLOCK_SECONDS,
        )
        return

    save_peer_observation(config["client_id"], endpoint, now)


def monitor_loop():
    panel = PanelClient()
    log.info(
        "Endpoint monitor started: interval=%.1fs window=%.1fs block=%.1fs",
        MONITOR_INTERVAL,
        ENDPOINT_WINDOW_SECONDS,
        PEER_BLOCK_SECONDS,
    )
    while True:
        try:
            now = utc_timestamp()
            restore_expired_blocks(panel, now)
            clients = panel.list_clients()
            clients_by_key = {
                client["publicKey"]: client
                for client in clients
                if client.get("publicKey")
            }
            for client in clients:
                if client.get("id"):
                    config = get_config_by_client_id(client["id"])
                    if config and (
                        config.get("public_key") != client.get("publicKey")
                        or config.get("client_name") != client.get("name")
                    ):
                        update_config_panel_data(
                            client["id"],
                            public_key=client.get("publicKey"),
                            client_name=client.get("name"),
                        )
            endpoints = read_endpoints()
            for public_key, endpoint in endpoints.items():
                process_endpoint(
                    panel, clients_by_key, public_key, endpoint, now
                )
        except Exception:
            log.exception("Monitor iteration failed")

        time.sleep(MONITOR_INTERVAL)

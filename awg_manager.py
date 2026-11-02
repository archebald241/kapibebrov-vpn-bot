import re
import subprocess
from pathlib import Path

from config import AWG_INTERFACE, AWG_PARAMS, CONFIGS_DIR, SERVER_CONFIG, SERVER_IP, SERVER_PORT


def _awg_cmd(*args: str) -> list[str]:
    import os

    if os.geteuid() == 0:
        return ["awg", *args]
    return ["sudo", "-n", "awg", *args]


def _run(cmd: list[str], *, input_data: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        input=input_data,
        capture_output=True,
        text=False if input_data else True,
        check=check,
    )


def generate_keypair() -> tuple[str, str]:
    private = _run(_awg_cmd("genkey")).stdout.strip()
    public = _run(_awg_cmd("pubkey"), input_data=private.encode()).stdout.strip()
    return private, public


def get_server_public_key() -> str:
    content = SERVER_CONFIG.read_text()
    match = re.search(r"^PrivateKey\s*=\s*(.+)$", content, re.MULTILINE)
    if not match:
        raise RuntimeError("Server private key not found in config")
    private = match.group(1).strip()
    return _run(_awg_cmd("pubkey"), input_data=private.encode()).stdout.strip()


def _format_obfuscation(prefix: str = "") -> str:
    lines = []
    for key, value in AWG_PARAMS.items():
        lines.append(f"{prefix}{key} = {value}")
    return "\n".join(lines)


def create_client_config(private_key: str, ip: str) -> str:
    server_public = get_server_public_key()
    return f"""[Interface]
PrivateKey = {private_key}
Address = {ip}/32
DNS = 1.1.1.1, 8.8.8.8
{_format_obfuscation()}

[Peer]
PublicKey = {server_public}
Endpoint = {SERVER_IP}:{SERVER_PORT}
AllowedIPs = 0.0.0.0/0, ::/0
PersistentKeepalive = 25
"""


def add_peer(public_key: str, ip: str):
    peer_block = f"""
[Peer]
PublicKey = {public_key}
AllowedIPs = {ip}/32
"""
    with SERVER_CONFIG.open("a") as f:
        f.write(peer_block)

    _run(_awg_cmd("syncconf", AWG_INTERFACE, str(SERVER_CONFIG)))


def remove_peer(public_key: str):
    content = SERVER_CONFIG.read_text()
    pattern = (
        r"\n?\[Peer\]\n"
        r"PublicKey = " + re.escape(public_key) + r"\n"
        r"AllowedIPs = [^\n]+\n"
    )
    updated = re.sub(pattern, "\n", content)
    SERVER_CONFIG.write_text(updated.rstrip() + "\n")
    _run(_awg_cmd("syncconf", AWG_INTERFACE, str(SERVER_CONFIG)))


def save_client_config(telegram_id: int, config: str) -> Path:
    path = CONFIGS_DIR / f"{telegram_id}.conf"
    path.write_text(config)
    return path


def show_interface() -> str:
    result = _run(_awg_cmd("show", AWG_INTERFACE), check=False)
    return result.stdout if result.returncode == 0 else ""


def parse_endpoints() -> dict[str, str]:
    result = _run(_awg_cmd("show", AWG_INTERFACE, "endpoints"), check=False)
    peers = {}
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and parts[1] != "(none)":
            peers[parts[0]] = parts[1]
    return peers


def parse_latest_handshakes() -> dict[str, int]:
    result = _run(_awg_cmd("show", AWG_INTERFACE, "latest-handshakes"), check=False)
    peers = {}
    for line in result.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            peers[parts[0]] = int(parts[1] or 0)
    return peers


def is_peer_online(public_key: str, max_age: int = 180) -> bool:
    handshakes = parse_latest_handshakes()
    ts = handshakes.get(public_key, 0)
    if ts == 0:
        return False
    import time

    return (int(time.time()) - ts) <= max_age

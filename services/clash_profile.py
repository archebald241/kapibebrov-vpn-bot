"""Personal Clash Meta profile. Values are quoted so passwords stay valid YAML."""

import json


def _q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _proxy_block(name: str, *, host: str, port: int, uuid: str, path: str) -> str:
    return "\n".join(
        [
            f"  - name: {_q(name)}",
            "    type: vless",
            f"    server: {_q(host)}",
            f"    port: {int(port)}",
            f"    uuid: {_q(uuid)}",
            "    network: ws",
            "    tls: true",
            "    udp: true",
            f"    servername: {_q(host)}",
            "    ws-opts:",
            f"      path: {_q(path)}",
            "      headers:",
            f"        Host: {_q(host)}",
            "    client-fingerprint: chrome",
        ]
    )


def render_profile(*, nodes: list[dict] | None = None, host: str | None = None, vless: dict | None = None) -> str:
    """Render one Clash profile with one or more VLESS WebSocket nodes.

    Preferred API is `nodes=[{name, host, port, uuid, path}, ...]`.
    Legacy `host` + `vless` still works for a single node named VLESS.
    """
    resolved: list[dict] = []
    if nodes:
        resolved = list(nodes)
    elif host and vless:
        resolved = [
            {
                "name": "VLESS",
                "host": host,
                "port": int(vless["port"]),
                "uuid": vless["uuid"],
                "path": vless["path"],
            }
        ]
    if not resolved:
        raise ValueError("A Clash profile needs at least one VLESS node")

    names: list[str] = []
    blocks: list[str] = []
    for index, node in enumerate(resolved):
        name = str(node.get("name") or f"VLESS-{index + 1}")
        # Clash proxy names must be unique within the profile.
        if name in names:
            name = f"{name}-{index + 1}"
        names.append(name)
        blocks.append(
            _proxy_block(
                name,
                host=str(node["host"]),
                port=int(node["port"]),
                uuid=str(node["uuid"]),
                path=str(node["path"]),
            )
        )

    select_lines = "\n".join(f"      - {_q(name)}" for name in names)
    return (
        "mixed-port: 7890\n"
        "allow-lan: false\n"
        "mode: rule\n"
        "log-level: info\n"
        "ipv6: true\n"
        "\n"
        "proxies:\n"
        f"{chr(10).join(blocks)}\n"
        "\n"
        "proxy-groups:\n"
        "  - name: PROXY\n"
        "    type: select\n"
        "    proxies:\n"
        f"{select_lines}\n"
        "\n"
        "rules:\n"
        "  - MATCH,PROXY\n"
    )

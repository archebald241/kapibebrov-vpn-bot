"""Personal Clash Meta profile. Values are quoted so passwords stay valid YAML."""

import json


def _q(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_profile(*, host: str, vless: dict | None) -> str:
    if not vless:
        raise ValueError("A Clash profile needs a VLESS user")
    proxy = "\n".join(
        [
            "  - name: VLESS",
            "    type: vless",
            f"    server: {_q(host)}",
            f"    port: {int(vless['port'])}",
            f"    uuid: {_q(vless['uuid'])}",
            "    network: ws",
            "    tls: true",
            "    udp: true",
            f"    servername: {_q(host)}",
            "    ws-opts:",
            f"      path: {_q(vless['path'])}",
            "      headers:",
            f"        Host: {_q(host)}",
            "    client-fingerprint: chrome",
        ]
    )
    return (
        "mixed-port: 7890\n"
        "allow-lan: false\n"
        "mode: rule\n"
        "log-level: info\n"
        "ipv6: true\n"
        "\n"
        "proxies:\n"
        f"{proxy}\n"
        "\n"
        "proxy-groups:\n"
        "  - name: PROXY\n"
        "    type: select\n"
        "    proxies:\n"
        "      - VLESS\n"
        "\n"
        "rules:\n"
        "  - MATCH,PROXY\n"
    )

"""Build client links from the live non-secret server parameters."""

import urllib.parse


def vless_link(*, uuid: str, host: str, port: int, path: str, name: str) -> str:
    query = urllib.parse.urlencode(
        {
            "encryption": "none",
            "security": "tls",
            "sni": host,
            "type": "ws",
            "host": host,
            "path": path,
        }
    )
    return f"vless://{uuid}@{host}:{port}?{query}#{urllib.parse.quote(name)}"


def client_outbounds(*, host: str, vless: dict | None) -> dict:
    outbounds = []
    if vless:
        outbounds.append(
            {
                "type": "vless",
                "tag": "vless-ws",
                "server": host,
                "server_port": vless["port"],
                "uuid": vless["uuid"],
                "transport": {
                    "type": "ws",
                    "path": vless["path"],
                    "headers": {"Host": host},
                },
                "tls": {
                    "enabled": True,
                    "server_name": host,
                    "utls": {"enabled": True, "fingerprint": "chrome"},
                },
            }
        )
    return {"outbounds": outbounds}

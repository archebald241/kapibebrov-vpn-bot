"""Run from the checkout using the system Python before installing sing-box."""
import json
import os
import re
import secrets
from pathlib import Path
from string import Template
from tempfile import NamedTemporaryFile

ENV = Path(".env")
CONFIG = Path("/etc/sing-box/config.json")


def write_private(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)


def bootstrap():
    if ENV.exists():
        values = dict(line.split("=", 1) for line in ENV.read_text().splitlines()
                      if "=" in line and not line.startswith("#"))
    else:
        if CONFIG.exists() or Path("vpn.db").exists():
            raise SystemExit("Existing state without .env. Restore the matching .env first.")
        domain = os.environ["DOMEN"].lower()
        values = dict(line.split("=", 1) for line in Path(".env.example").read_text().splitlines() if line)
        values.update(BOT_TOKEN=os.environ["BOT_TOKEN"],
                      ADMIN_TELEGRAM_ID=os.environ["ADMIN_TELEGRAM_ID"],
                      MINIAPP_URL=f"https://{domain}", MINIAPP_ORIGIN=f"https://{domain}",
                      VPN_ENDPOINT_HOST=domain, SESSION_SECRET=secrets.token_hex(32),
                      CLASH_API_SECRET=secrets.token_hex(32))

    domain = values.get("MINIAPP_ORIGIN", "").removeprefix("https://").rstrip("/")
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(domain) > 253 or not re.fullmatch(rf"(?:{label}\.)+[a-z]{{2,63}}", domain):
        raise SystemExit("Invalid DOMEN. Use a DNS name without scheme, path or port.")
    if not re.fullmatch(r"[1-9]\d*:[A-Za-z0-9_-]{20,}", values.get("BOT_TOKEN", "")):
        raise SystemExit("Invalid BOT_TOKEN")
    if not re.fullmatch(r"[1-9][0-9]{0,17}", values.get("ADMIN_TELEGRAM_ID", "")):
        raise SystemExit("Invalid ADMIN_TELEGRAM_ID")
    for key in ("SESSION_SECRET", "CLASH_API_SECRET", "MINIAPP_URL", "VPN_ENDPOINT_HOST"):
        if not values.get(key):
            raise SystemExit(f"Missing {key} in .env")
    if values.get("SINGBOX_CONFIG") != str(CONFIG):
        raise SystemExit(f"Expected SINGBOX_CONFIG={CONFIG}")
    if not ENV.exists():
        write_private(ENV, "".join(f"{key}={value}\n" for key, value in values.items()))
    ENV.chmod(0o600)

    if not CONFIG.exists():
        if Path("vpn.db").exists():
            raise SystemExit("Restore missing sing-box config before redeploying an existing database.")
        template = Template(Path("deploy/daughter-singbox.json.j2").read_text())
        cfg = json.loads(template.substitute(ws_path="/edge-" + secrets.token_hex(16), clash_secret=""))
        cfg["experimental"]["clash_api"]["secret"] = values["CLASH_API_SECRET"]
        write_private(CONFIG, json.dumps(cfg, indent=2) + "\n")

    cfg = json.loads(CONFIG.read_text())
    inbound = next((i for i in cfg.get("inbounds", []) if i.get("tag") == "vless-ws"), {})
    path = inbound.get("transport", {}).get("path", "")
    if (inbound.get("listen") != "127.0.0.1" or inbound.get("listen_port") != 18080
            or not re.fullmatch(r"/[A-Za-z0-9_/-]+", path)
            or cfg.get("experimental", {}).get("clash_api", {}).get("secret") != values["CLASH_API_SECRET"]):
        raise SystemExit("Existing sing-box configuration incompatible with .env or nginx")
    print(domain, path)


if __name__ == "__main__":
    bootstrap()

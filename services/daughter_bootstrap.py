"""SSH bootstrap for thin daughter VPN nodes (sing-box + nginx edge only)."""

from __future__ import annotations

import ipaddress
import logging
import secrets
import socket
from pathlib import Path
from string import Template

import sb_store
from services.remote_ssh import RemoteSSHError, run, ssh_session, write_file
from services.secrets_crypto import decrypt_secret

log = logging.getLogger(__name__)

_DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
_NGINX_TEMPLATE = _DEPLOY / "daughter-edge.nginx.j2"
_SINGBOX_TEMPLATE = _DEPLOY / "daughter-singbox.json.j2"
_CLOUDFLARE_REALIP = _DEPLOY / "cloudflare-realip.nginx"

# Cloudflare IP ranges used only to accept DNS that points at the proxy, not the origin.
_CLOUDFLARE_NETS = (
    "103.21.244.0/22",
    "103.22.200.0/22",
    "103.31.4.0/22",
    "104.16.0.0/13",
    "104.24.0.0/14",
    "108.162.192.0/18",
    "131.0.72.0/22",
    "141.101.64.0/18",
    "162.158.0.0/15",
    "172.64.0.0/13",
    "173.245.48.0/20",
    "188.114.96.0/20",
    "190.93.240.0/20",
    "197.234.240.0/22",
    "198.41.128.0/17",
)


class BootstrapError(RuntimeError):
    """Raised when precheck or install fails."""


def _render(template_path: Path, **values: str) -> str:
    text = template_path.read_text(encoding="utf-8")
    return Template(text).safe_substitute(**values)


def _is_cloudflare(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in ipaddress.ip_network(net) for net in _CLOUDFLARE_NETS)


def _check_domain_dns(domain: str, expected_ip: str) -> None:
    try:
        answers = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BootstrapError(f"Domain {domain} does not resolve: {exc}") from exc
    resolved = sorted({item[4][0] for item in answers})
    if expected_ip in resolved:
        return
    if any(_is_cloudflare(addr) for addr in resolved):
        return
    raise BootstrapError(
        f"Domain {domain} resolves to {', '.join(resolved)}, expected {expected_ip} "
        "or a Cloudflare proxy address"
    )


def _precheck(client, *, domain: str, ip: str) -> list[str]:
    notes: list[str] = []
    os_release = run(client, "cat /etc/os-release", timeout=20).stdout
    if "ID=ubuntu" not in os_release and 'ID="ubuntu"' not in os_release:
        if "ID=debian" not in os_release and 'ID="debian"' not in os_release:
            raise BootstrapError("Only Ubuntu 22.04/24.04 or Debian-like hosts with apt are supported")
    version = ""
    for line in os_release.splitlines():
        if line.startswith("VERSION_ID="):
            version = line.split("=", 1)[1].strip().strip('"')
    if version and version not in {"22.04", "24.04", "12", "11"}:
        notes.append(f"OS version {version} is not in the tested set")

    who = run(client, "id -u", timeout=10).stdout.strip()
    if who != "0":
        raise BootstrapError("SSH user must be root for bootstrap")

    for port in (80, 443):
        occupied = run(
            client,
            f"ss -lntp | awk '$4 ~ /:{port}$/ {{print $0}}' || true",
            timeout=20,
            check=False,
        ).stdout.strip()
        if not occupied:
            continue
        if "nginx" in occupied:
            notes.append(f"TCP {port} already used by nginx; site will be replaced")
        else:
            raise BootstrapError(f"TCP {port} is already in use:\n{occupied}")

    for port in (18080, 9090):
        local = run(
            client,
            f"ss -lntp | awk '$4 ~ /127.0.0.1:{port}$/ || $4 ~ /\\[::1\\]:{port}$/ {{print $0}}' || true",
            timeout=20,
            check=False,
        ).stdout.strip()
        if local and "sing-box" not in local:
            raise BootstrapError(f"localhost:{port} is already in use:\n{local}")

    curl = run(
        client,
        "curl -fsS -o /dev/null -w '%{http_code}' --max-time 15 https://deb.debian.org || "
        "curl -fsS -o /dev/null -w '%{http_code}' --max-time 15 https://archive.ubuntu.com || true",
        timeout=40,
        check=False,
    )
    if curl.exit_code != 0 and "200" not in curl.stdout and "301" not in curl.stdout and "302" not in curl.stdout:
        raise BootstrapError("Host cannot reach the public HTTPS package mirrors")

    _check_domain_dns(domain, ip)
    return notes


def _install_singbox(client, step, log_lines: list[str]) -> None:
    """Install sing-box via the official apt repo, with a GitHub .deb fallback."""
    already = run(client, "command -v sing-box >/dev/null 2>&1 && sing-box version || true", check=False)
    if already.exit_code == 0 and "sing-box version" in (already.stdout or ""):
        log_lines.append(already.stdout.strip()[-500:])
        return

    # Primary: https://sing-box.sagernet.org/installation/package-manager/
    repo = run(
        client,
        "bash -c '"
        "set -euo pipefail; "
        "mkdir -p /etc/apt/keyrings; "
        "curl -fsSL https://sing-box.app/gpg.key -o /etc/apt/keyrings/sagernet.asc; "
        "chmod a+r /etc/apt/keyrings/sagernet.asc; "
        "printf \"%s\\n\" "
        "\"Types: deb\" "
        "\"URIs: https://deb.sagernet.org/\" "
        "\"Suites: *\" "
        "\"Components: *\" "
        "\"Enabled: yes\" "
        "\"Signed-By: /etc/apt/keyrings/sagernet.asc\" "
        "> /etc/apt/sources.list.d/sagernet.sources; "
        "export DEBIAN_FRONTEND=noninteractive; "
        "apt-get update -y; "
        "apt-get install -y sing-box"
        "'",
        timeout=600,
        check=False,
    )
    if repo.ok and run(client, "command -v sing-box", check=False).ok:
        log_lines.append((repo.stdout or "sing-box apt install ok").strip()[-1500:])
        return

    log_lines.append((repo.stderr or repo.stdout or "apt repo install failed").strip()[-1500:])

    # Fallback: latest GitHub release .deb (amd64/arm64).
    fallback = run(
        client,
        "bash -c '"
        "set -euo pipefail; "
        "arch=$(dpkg --print-architecture); "
        "ver=$(curl -fsSL https://api.github.com/repos/SagerNet/sing-box/releases/latest | "
        "python3 -c \"import sys,json; print(json.load(sys.stdin)[\\\"tag_name\\\"].lstrip(\\\"v\\\"))\"); "
        "test -n \"$ver\"; "
        "deb=\"sing-box_${ver}_linux_${arch}.deb\"; "
        "url=\"https://github.com/SagerNet/sing-box/releases/download/v${ver}/${deb}\"; "
        "curl -fsSL -o \"/tmp/${deb}\" \"$url\"; "
        "dpkg -i \"/tmp/${deb}\" || apt-get install -yf; "
        "rm -f \"/tmp/${deb}\"; "
        "command -v sing-box"
        "'",
        timeout=600,
        check=False,
    )
    if not fallback.ok:
        detail = (fallback.stderr or fallback.stdout or repo.stderr or "unknown error").strip()
        raise BootstrapError(f"sing-box install failed:\n{detail[-2000:]}")
    log_lines.append((fallback.stdout or "sing-box github deb ok").strip()[-1500:])


def _install(client, *, domain: str, ws_path: str, clash_secret: str) -> str:
    log_lines: list[str] = []

    def step(command: str, *, timeout: float = 300):
        result = run(client, command, timeout=timeout)
        if result.stdout.strip():
            log_lines.append(result.stdout.strip()[-2000:])
        return result

    step("export DEBIAN_FRONTEND=noninteractive; apt-get update -y", timeout=300)
    step(
        "export DEBIAN_FRONTEND=noninteractive; "
        "apt-get install -y curl ca-certificates gnupg nginx certbot python3-certbot-nginx",
        timeout=600,
    )
    _install_singbox(client, step, log_lines)
    step("install -d -m 755 /etc/sing-box /var/backups/sing-box /var/www/html")

    singbox_cfg = _render(_SINGBOX_TEMPLATE, ws_path=ws_path, clash_secret=clash_secret)
    write_file(client, "/etc/sing-box/config.json", singbox_cfg, mode=0o600)
    check = run(client, "sing-box check -c /etc/sing-box/config.json", timeout=30)
    log_lines.append(check.stdout.strip() or "sing-box check ok")

    # Ensure a stable unit that always points at our config.json (package unit may use -C).
    unit = """[Unit]
Description=sing-box daughter
After=network.target
Documentation=https://sing-box.sagernet.org/

[Service]
Type=simple
ExecStart=/usr/bin/sing-box run -c /etc/sing-box/config.json
Restart=on-failure
RestartSec=3
LimitNOFILE=1048576

[Install]
WantedBy=multi-user.target
"""
    write_file(client, "/etc/systemd/system/sing-box.service", unit, mode=0o644)
    step("systemctl daemon-reload")
    step("systemctl enable --now sing-box")

    # Issue cert before enabling the TLS site. Use webroot on port 80.
    http_only = f"""server {{
    listen 80;
    listen [::]:80;
    server_name {domain};
    location ^~ /.well-known/acme-challenge/ {{
        root /var/www/html;
    }}
    location / {{
        return 200 'ok';
        add_header Content-Type text/plain;
    }}
}}
"""
    write_file(client, f"/etc/nginx/sites-available/daughter-{domain}.conf", http_only, mode=0o644)
    step("rm -f /etc/nginx/sites-enabled/default")
    step(f"ln -sfn /etc/nginx/sites-available/daughter-{domain}.conf /etc/nginx/sites-enabled/daughter-{domain}.conf")
    step("nginx -t")
    step("systemctl enable --now nginx")
    step("systemctl reload nginx")

    cert = run(
        client,
        f"certbot certonly --webroot -w /var/www/html -d {domain} "
        f"--non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring",
        timeout=300,
        check=False,
    )
    if cert.exit_code != 0:
        raise BootstrapError(f"certbot failed:\n{(cert.stderr or cert.stdout).strip()}")
    log_lines.append((cert.stdout or "certbot ok").strip()[-1500:])

    step("install -d -m 755 /etc/nginx/snippets")
    write_file(
        client,
        "/etc/nginx/snippets/cloudflare-realip.nginx",
        _CLOUDFLARE_REALIP.read_text(encoding="utf-8"),
        mode=0o644,
    )
    nginx_full = _render(_NGINX_TEMPLATE, domain=domain, ws_path=ws_path)
    write_file(client, f"/etc/nginx/sites-available/daughter-{domain}.conf", nginx_full, mode=0o644)
    step("nginx -t")
    step("systemctl reload nginx")

    listening = run(
        client,
        "ss -lnt | awk '$4 ~ /:443$/ || $4 ~ /127.0.0.1:18080$/ {print $0}'",
        timeout=20,
        check=False,
    ).stdout
    if ":443" not in listening or "18080" not in listening:
        raise BootstrapError(f"Ports 443/18080 not listening after install:\n{listening}")
    log_lines.append(listening.strip())
    return "\n".join(line for line in log_lines if line)[-4000:]


def bootstrap_server(server_id: int, session_secret: str) -> dict:
    """Run precheck + install for one server. Caller should claim_bootstrap first."""
    row = sb_store.get_server_raw(server_id)
    if row is None:
        raise BootstrapError("Server was not found")
    password = decrypt_secret(session_secret, row["ssh_password_enc"])
    clash_secret = secrets.token_urlsafe(24)
    try:
        with ssh_session(host=row["ip"], password=password, timeout=25) as client:
            notes = _precheck(client, domain=row["domain"], ip=row["ip"])
            detail = _install(
                client,
                domain=row["domain"],
                ws_path=row["ws_path"],
                clash_secret=clash_secret,
            )
            if notes:
                detail = "Precheck notes:\n" + "\n".join(notes) + "\n\n" + detail
        sb_store.update_server(
            server_id,
            bootstrap_status="ok",
            bootstrap_detail=detail[-4000:],
            bootstrap_at=sb_store.utcnow_str(),
            reachability="connected",
        )
        return sb_store.get_server(server_id) or {}
    except (BootstrapError, RemoteSSHError) as exc:
        sb_store.update_server(
            server_id,
            bootstrap_status="failed",
            bootstrap_detail=str(exc)[-4000:],
            bootstrap_at=sb_store.utcnow_str(),
            reachability="offline",
        )
        raise
    except Exception as exc:  # noqa: BLE001 - persist unexpected failures for the admin UI
        log.exception("Daughter bootstrap crashed for server %s", server_id)
        sb_store.update_server(
            server_id,
            bootstrap_status="failed",
            bootstrap_detail=f"Unexpected error: {exc}"[-4000:],
            bootstrap_at=sb_store.utcnow_str(),
            reachability="offline",
        )
        raise BootstrapError(str(exc)) from exc

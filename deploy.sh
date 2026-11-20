#!/usr/bin/env bash
# Rare infra refresh on the current server: nginx site, Cloudflare real_ip
# snippet and vpn-miniapp systemd unit.
#
# Run as root from the checkout (/root/vpn-manager):
#   ./deploy.sh
#
# Does not pull code, build the miniapp, renew certificates or restart
# sing-box. For day-to-day app updates use ./update.sh
# For a blank server keep using bootstrap.sh + state.tar.gz.

set -euo pipefail
export LANG=C.UTF-8
export LC_ALL=C.UTF-8

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NGINX_SITE_SRC="$ROOT/deploy/vpn-miniapp.nginx"
NGINX_SITE_DST="/etc/nginx/sites-available/vpn-miniapp"
CF_REALIP_SRC="$ROOT/deploy/cloudflare-realip.nginx"
CF_REALIP_DST="/etc/nginx/snippets/cloudflare-realip.nginx"
UNIT_SRC="$ROOT/deploy/vpn-miniapp.service"
UNIT_DST="/etc/systemd/system/vpn-miniapp.service"

log() { printf '==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage: ./deploy.sh

  Refreshes nginx site, Cloudflare real_ip snippet and vpn-miniapp unit.
  Certificates are left as-is (existing live/ directory name is preserved).
  Day-to-day app updates: ./update.sh
EOF
}

if [[ "${1-}" == "-h" || "${1-}" == "--help" ]]; then
    usage
    exit 0
fi
[[ $# -eq 0 ]] || die "Unknown argument: $1 (see --help)"

[[ "$(id -u)" -eq 0 ]] || die "Run as root"
[[ -f "$ROOT/.env" ]] || die "Missing $ROOT/.env"
[[ -f "$NGINX_SITE_SRC" && -f "$CF_REALIP_SRC" ]] || die "Missing files under deploy/"

read_env_domain() {
    local origin host
    origin=$(awk -F= '/^MINIAPP_ORIGIN=/{print substr($0, index($0,$2)); exit}' "$ROOT/.env" | tr -d '\r')
    host=$(awk -F= '/^VPN_ENDPOINT_HOST=/{print substr($0, index($0,$2)); exit}' "$ROOT/.env" | tr -d '\r')
    if [[ -z "$host" ]]; then
        host=$(awk -F= '/^SERVER_IP=/{print substr($0, index($0,$2)); exit}' "$ROOT/.env" | tr -d '\r')
    fi
    if [[ -n "$origin" ]]; then
        origin=${origin#https://}
        origin=${origin#http://}
        origin=${origin%%/*}
        printf '%s' "$origin"
        return
    fi
    printf '%s' "$host"
}

main() {
    local domain cert_name existing
    umask 022
    domain=$(read_env_domain)
    [[ -n "$domain" ]] || die "Cannot detect domain from .env (MINIAPP_ORIGIN / VPN_ENDPOINT_HOST)"

    log "Installing Cloudflare real_ip snippet"
    install -d -m 755 /etc/nginx/snippets
    install -m 644 "$CF_REALIP_SRC" "$CF_REALIP_DST"

    log "Installing nginx site for ${domain}"
    install -d -m 755 /etc/nginx/sites-available /etc/nginx/sites-enabled
    cert_name="$domain"
    if [[ -f "$NGINX_SITE_DST" ]]; then
        existing=$(sed -n 's|.*ssl_certificate /etc/letsencrypt/live/\([^/]*\)/fullchain.pem;|\1|p' "$NGINX_SITE_DST" | head -n1)
        if [[ -n "$existing" && -d "/etc/letsencrypt/live/$existing" ]]; then
            cert_name="$existing"
        fi
    fi
    if [[ ! -d "/etc/letsencrypt/live/$cert_name" ]]; then
        die "Certificate directory missing: /etc/letsencrypt/live/$cert_name"
    fi

    sed \
        -e "s/server_name vpn\\.kapitanov\\.site;/server_name ${domain};/" \
        -e "s|/etc/letsencrypt/live/vpn\\.kapitanov\\.site/|/etc/letsencrypt/live/${cert_name}/|g" \
        "$NGINX_SITE_SRC" >"$NGINX_SITE_DST"
    chmod 644 "$NGINX_SITE_DST"
    ln -sfn "$NGINX_SITE_DST" /etc/nginx/sites-enabled/vpn-miniapp
    rm -f /etc/nginx/sites-enabled/default

    if [[ -f "$UNIT_SRC" ]]; then
        log "Refreshing vpn-miniapp systemd unit"
        install -m 644 "$UNIT_SRC" "$UNIT_DST"
        systemctl daemon-reload
    fi

    nginx -t
    systemctl reload nginx
    log "Infra deploy finished (certs unchanged, panel not rebuilt)"
}

main "$@"

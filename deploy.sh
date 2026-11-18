#!/usr/bin/env bash
# Update vpn-manager on the current server in place.
# Run as root from the checkout (default /root/vpn-manager):
#   ./deploy.sh
#   ./deploy.sh --skip-git
#   ./deploy.sh --skip-frontend
#   ./deploy.sh --skip-nginx
#
# Does not migrate a new host and does not restart sing-box.
# For a blank server keep using bootstrap.sh + state.tar.gz.

set -euo pipefail
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export DEBIAN_FRONTEND=noninteractive

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WWW_ROOT="${WWW_ROOT:-/var/www/vpn-miniapp}"
NGINX_SITE_SRC="$ROOT/deploy/vpn-miniapp.nginx"
NGINX_SITE_DST="/etc/nginx/sites-available/vpn-miniapp"
CF_REALIP_SRC="$ROOT/deploy/cloudflare-realip.nginx"
CF_REALIP_DST="/etc/nginx/snippets/cloudflare-realip.nginx"
UNIT_SRC="$ROOT/deploy/vpn-miniapp.service"
UNIT_DST="/etc/systemd/system/vpn-miniapp.service"

DO_GIT=1
DO_DEPS=1
DO_FRONTEND=1
DO_NGINX=1
DO_RESTART=1
GIT_BRANCH=""

log() { printf '==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage: ./deploy.sh [options]

  --skip-git         Do not git fetch/pull
  --skip-deps        Do not refresh Python venvs / pip
  --skip-frontend    Do not npm install/build miniapp
  --skip-nginx       Do not refresh nginx site / Cloudflare real_ip snippet
  --no-restart       Do not restart vpn-manager / vpn-miniapp
  --branch NAME      Checkout/pull this branch (default: current branch)
  -h, --help         Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --skip-git) DO_GIT=0 ;;
        --skip-deps) DO_DEPS=0 ;;
        --skip-frontend) DO_FRONTEND=0 ;;
        --skip-nginx) DO_NGINX=0 ;;
        --no-restart) DO_RESTART=0 ;;
        --branch)
            shift
            [[ $# -gt 0 ]] || die "--branch needs a value"
            GIT_BRANCH="$1"
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            die "Unknown option: $1"
            ;;
    esac
    shift
done

[[ "$(id -u)" -eq 0 ]] || die "Run as root"
[[ -f "$ROOT/requirements.txt" && -f "$ROOT/requirements-api.txt" ]] || die "Run from the vpn-manager checkout"
[[ -f "$ROOT/.env" ]] || die "Missing $ROOT/.env"
[[ -d "$ROOT/venv" && -d "$ROOT/venv-api" ]] || die "Missing venv or venv-api; create them before deploy"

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

install_nginx() {
    local domain cert_name
    domain=$(read_env_domain)
    [[ -n "$domain" ]] || die "Cannot detect domain from .env (MINIAPP_ORIGIN / VPN_ENDPOINT_HOST)"

    log "Installing Cloudflare real_ip snippet"
    install -d -m 755 /etc/nginx/snippets
    install -m 644 "$CF_REALIP_SRC" "$CF_REALIP_DST"

    log "Installing nginx site for ${domain}"
    install -d -m 755 /etc/nginx/sites-available /etc/nginx/sites-enabled
    # Keep an existing certificate directory name if the site already points elsewhere.
    cert_name="$domain"
    if [[ -f "$NGINX_SITE_DST" ]]; then
        local existing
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
}

update_git() {
    log "Updating git checkout"
    git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "$ROOT is not a git checkout"
    if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then
        die "Working tree is dirty; commit/stash local changes or pass --skip-git"
    fi
    git -C "$ROOT" fetch origin
    if [[ -n "$GIT_BRANCH" ]]; then
        git -C "$ROOT" checkout "$GIT_BRANCH"
        git -C "$ROOT" pull --ff-only origin "$GIT_BRANCH"
    else
        local branch
        branch=$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)
        [[ "$branch" != "HEAD" ]] || die "Detached HEAD; pass --branch NAME"
        git -C "$ROOT" pull --ff-only origin "$branch"
    fi
    log "Now at $(git -C "$ROOT" rev-parse --short HEAD)"
}

update_deps() {
    log "Refreshing Python dependencies"
    "$ROOT/venv/bin/pip" install --disable-pip-version-check -r "$ROOT/requirements.txt"
    "$ROOT/venv-api/bin/pip" install --disable-pip-version-check -r "$ROOT/requirements-api.txt"
}

ensure_node() {
    if command -v npm >/dev/null 2>&1; then
        local major
        major=$(node -p "process.versions.node.split('.')[0]" 2>/dev/null || echo 0)
        if [[ "$major" =~ ^[0-9]+$ ]] && (( major >= 18 )); then
            return 0
        fi
        log "Node $(node -v 2>/dev/null || echo unknown) is too old for the miniapp build; installing Node 20"
    else
        log "npm is missing; installing Node 20"
    fi
    apt-get update
    apt-get install -y ca-certificates curl gnupg
    install -d -m 755 /etc/apt/keyrings
    if [[ ! -f /etc/apt/keyrings/nodesource.gpg ]]; then
        curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
            | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg
    fi
    echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_20.x nodistro main" \
        >/etc/apt/sources.list.d/nodesource.list
    apt-get update
    apt-get install -y nodejs
    command -v npm >/dev/null 2>&1 || die "nodejs/npm install failed"
    log "Node $(node -v), npm $(npm -v)"
}

build_frontend() {
    ensure_node
    log "Building miniapp into ${WWW_ROOT}"
    install -d -m 755 "$WWW_ROOT"
    (
        cd "$ROOT/miniapp"
        npm install --no-fund --no-audit
        MINIAPP_OUTDIR="$WWW_ROOT" npm run build
    )
}

restart_services() {
    log "Restarting panel services"
    systemctl restart vpn-miniapp
    systemctl restart vpn-manager
    sleep 1
    systemctl is-active --quiet vpn-miniapp || die "vpn-miniapp is not active"
    systemctl is-active --quiet vpn-manager || die "vpn-manager is not active"
    if curl -fsS -o /dev/null "http://127.0.0.1:8787/api/health"; then
        log "API health check ok"
    else
        die "vpn-miniapp is active but /api/health failed"
    fi
}

main() {
    umask 022
    cd "$ROOT"

    if (( DO_GIT )); then
        update_git
    else
        log "Skipping git"
    fi
    if (( DO_DEPS )); then
        update_deps
    else
        log "Skipping Python deps"
    fi
    if (( DO_FRONTEND )); then
        build_frontend
    else
        log "Skipping frontend build"
    fi
    if (( DO_NGINX )); then
        install_nginx
    else
        log "Skipping nginx"
    fi
    if (( DO_RESTART )); then
        restart_services
    else
        log "Skipping service restart"
    fi
    log "Deploy finished"
}

main "$@"

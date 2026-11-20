#!/usr/bin/env bash
# Daily app update on the current server.
# Run as root from the checkout (/root/vpn-manager):
#   ./update.sh
#   ./update.sh --skip-git
#   ./update.sh --frontend-only
#
# Updates code, Python deps, miniapp build and restarts panel services.
# Does not touch nginx, certificates or sing-box.
# For nginx/unit changes use ./deploy.sh

set -euo pipefail
export LANG=C.UTF-8
export LC_ALL=C.UTF-8
export DEBIAN_FRONTEND=noninteractive

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WWW_ROOT="${WWW_ROOT:-/var/www/vpn-miniapp}"

DO_GIT=1
DO_DEPS=1
DO_FRONTEND=1
DO_RESTART=1
GIT_BRANCH=""

log() { printf '==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage: ./update.sh [options]

  --skip-git         Do not git fetch/pull
  --skip-deps        Do not refresh Python venvs / pip
  --skip-frontend    Do not npm install/build miniapp
  --frontend-only    Only build miniapp (implies --skip-git --skip-deps)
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
        --frontend-only)
            DO_GIT=0
            DO_DEPS=0
            DO_FRONTEND=1
            ;;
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
[[ -d "$ROOT/venv" && -d "$ROOT/venv-api" ]] || die "Missing venv or venv-api; create them before update"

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
    if (( DO_RESTART )); then
        restart_services
    else
        log "Skipping service restart"
    fi
    log "Update finished"
}

main "$@"

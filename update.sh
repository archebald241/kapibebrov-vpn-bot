#!/usr/bin/env bash
# Fetch once, then run the updater from the new revision.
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

parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --skip-git) DO_GIT=0 ;;
            --skip-deps) DO_DEPS=0 ;;
            --skip-frontend) DO_FRONTEND=0 ;;
            --frontend-only)
                DO_GIT=0
                DO_DEPS=0
                DO_RESTART=0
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
}
parse_args "$@"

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
    local branch
    branch=${GIT_BRANCH:-$(git symbolic-ref --quiet --short HEAD || true)}
    [[ -n "$branch" ]] || die "Detached HEAD; pass --branch NAME"
    git check-ref-format --branch "$branch" >/dev/null
    git fetch origin "refs/heads/$branch"
    local target
    target=$(git rev-parse FETCH_HEAD)
    if git show-ref --verify --quiet "refs/heads/$branch"; then
        git merge-base --is-ancestor "refs/heads/$branch" "$target" || die "Local commits diverge from origin/$branch"
        git switch "$branch"
        git merge --ff-only "$target"
    else
        git switch -c "$branch" "$target"
    fi
    log "Now at $(git rev-parse --short HEAD)"
    export VPN_AFTER_FETCH=1
    exec "$ROOT/update.sh" "$@"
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
        if [[ "$major" =~ ^[0-9]+$ ]] && (( major >= 22 )); then
            return 0
        fi
        log "Node $(node -v 2>/dev/null || echo unknown) is too old for the miniapp build; installing Node 22"
    else
        log "npm is missing; installing Node 22"
    fi
    apt-get update
    apt-get install -y ca-certificates curl gnupg
    install -d -m 755 /etc/apt/keyrings
    if [[ ! -f /etc/apt/keyrings/nodesource.gpg ]]; then
        curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
            | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg
    fi
    echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" \
        >/etc/apt/sources.list.d/nodesource.list
    apt-get update
    apt-get install -y nodejs
    command -v npm >/dev/null 2>&1 || die "nodejs/npm install failed"
    log "Node $(node -v), npm $(npm -v)"
}

build_frontend() {
    [[ "$WWW_ROOT" == /* && "$WWW_ROOT" != */ && ! -L "$WWW_ROOT" ]] || die "Expected an absolute static directory without trailing slash"
    if [[ -d "$WWW_ROOT" && ! -f "$WWW_ROOT/index.html" && -n "$(ls -A "$WWW_ROOT")" ]]; then
        die "Refusing to replace non-empty directory without index.html: $WWW_ROOT"
    fi
    ensure_node
    log "Building miniapp into ${WWW_ROOT}"
    (
        cd "$ROOT/miniapp"
        npm ci --no-fund --no-audit
        stage=$(mktemp -d "${WWW_ROOT}.build.XXXXXXXX")
        trap 'rm -rf -- "$stage"' EXIT
        MINIAPP_OUTDIR="$stage" npm run build
        [[ -s "$stage/index.html" ]] || die "Missing built index.html"
        chmod 755 "$stage"
        previous="$stage.previous"
        if [[ -d "$WWW_ROOT" ]]; then mv "$WWW_ROOT" "$previous"; fi
        if ! mv "$stage" "$WWW_ROOT"; then
            if [[ -d "$previous" ]]; then mv "$previous" "$WWW_ROOT"; fi
            die "Failed to publish miniapp"
        fi
        rm -rf -- "$previous"
    )
}

restart_services() {
    log "Restarting panel services"
    systemctl restart vpn-miniapp
    systemctl restart vpn-manager
    sleep 2
    systemctl is-active --quiet vpn-miniapp || die "vpn-miniapp is not active"
    systemctl is-active --quiet vpn-manager || die "vpn-manager is not active"
    if curl -fsS --retry 10 --retry-delay 1 --retry-connrefused -o /dev/null "http://127.0.0.1:8787/api/health"; then
        log "API health check ok"
    else
        die "vpn-miniapp is active but /api/health failed"
    fi
}

main() {
    umask 022
    cd "$ROOT"

    local marker="" applied=""
    if (( DO_GIT )); then
        if [[ ${VPN_AFTER_FETCH:-} != 1 ]]; then update_git "$@"; fi
        unset VPN_AFTER_FETCH
        if (( DO_DEPS && DO_FRONTEND && DO_RESTART )); then
            marker=$(git rev-parse --git-path vpn-applied)
            if [[ -s "$marker" ]]; then applied=$(cat "$marker"); fi
            if [[ "$applied" == "$(git rev-parse HEAD)" ]]; then
                log "Already up to date"
                return
            fi
            if [[ -z "$applied" ]] || ! git diff --quiet "$applied" HEAD -- deploy.sh deploy/ .env.example; then
                log "Applying infrastructure via deploy.sh"
                exec "$ROOT/deploy.sh"
            fi
        else
            # A partial update may leave services at different revisions.
            : > "$(git rev-parse --git-path vpn-applied)"
        fi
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
    if [[ -n "$marker" ]]; then git rev-parse HEAD > "$marker"; fi
    log "Update finished"
}

main "$@"

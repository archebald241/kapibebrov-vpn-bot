#!/usr/bin/env bash
set -euo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8 DEBIAN_FRONTEND=noninteractive
umask 022
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$ROOT"
die() { echo "ERROR: $*" >&2; exit 1; }

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo "Usage: sudo ./deploy.sh (Debian/Ubuntu with systemd, DNS and TCP 80/443 ready)"
    exit 0
fi
[[ $# == 0 && $EUID == 0 ]] || die "Run sudo ./deploy.sh"
[[ -d /run/systemd/system && -x /usr/bin/apt-get ]] || die "Requires Debian/Ubuntu with systemd"
[[ $ROOT =~ ^/[a-zA-Z0-9_./-]+$ ]] || die "Use a simple checkout path without spaces"

if [[ ! -f .env ]]; then
    read -rs -p 'BOT_TOKEN=' BOT_TOKEN
    echo
    read -r -p 'ADMIN_TELEGRAM_ID=' ADMIN_TELEGRAM_ID
    read -r -p 'DOMEN=' DOMEN
fi
if ! command -v python3 >/dev/null; then
    apt-get update
    apt-get install -y python3
fi
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || die "Python 3.10+ required"
settings=$(BOT_TOKEN="${BOT_TOKEN:-}" ADMIN_TELEGRAM_ID="${ADMIN_TELEGRAM_ID:-}" DOMEN="${DOMEN:-}" python3 deploy/bootstrap.py)
unset BOT_TOKEN ADMIN_TELEGRAM_ID DOMEN
read -r domain ws_path <<< "$settings"

apt-get update
apt-get install -y ca-certificates curl gnupg git python3-venv nginx certbot
if [[ ! -x /usr/bin/sing-box ]]; then
    install -d -m 755 /etc/apt/keyrings
    curl -fsSL https://sing-box.app/gpg.key -o /etc/apt/keyrings/sagernet.asc
    cat >/etc/apt/sources.list.d/sagernet.sources <<'REPO'
Types: deb
URIs: https://deb.sagernet.org/
Suites: *
Components: *
Signed-By: /etc/apt/keyrings/sagernet.asc
REPO
    apt-get update
    apt-get -o Dpkg::Options::=--force-confold install -y sing-box
fi
chmod 600 /etc/sing-box/config.json
/usr/bin/sing-box check -c /etc/sing-box/config.json
install -d -m 700 /var/backups/sing-box
python3 -m venv venv
python3 -m venv venv-api
WWW_ROOT=/var/www/vpn-miniapp ./update.sh --skip-git --no-restart
(umask 077; venv-api/bin/python -c 'import database; database.init()')
chmod 600 vpn.db

install -d -m 755 /var/www/vpn-acme /etc/nginx/snippets
install -m 644 deploy/cloudflare-realip.nginx /etc/nginx/snippets/
site=/etc/nginx/sites-available/vpn-miniapp
install_site() {
    local name=$1
    local dst=/etc/nginx/sites-available/$name
    cat > "$dst.new"
    if [[ -f $dst ]]; then cp "$dst" "$dst.previous"; fi
    mv "$dst.new" "$dst"
    ln -sfn "$dst" "/etc/nginx/sites-enabled/$name"
    if ! nginx -t; then
        if [[ -f $dst.previous ]]; then
            mv "$dst.previous" "$dst"
        else
            unlink "/etc/nginx/sites-enabled/$name"
        fi
        die "nginx config failed validation"
    fi
    rm -f "$dst.previous"
    systemctl reload-or-restart nginx
}

systemctl enable nginx
sed "s/__DOMAIN__/$domain/g" deploy/http.nginx | install_site vpn-acme
cert=$domain
if [[ -f $site ]]; then
    existing=$(sed -n 's|.*ssl_certificate /etc/letsencrypt/live/\([^/]*\)/fullchain.pem;|\1|p' "$site")
    if [[ $existing == "$domain"-[0-9][0-9][0-9][0-9] ]]; then cert=$existing; fi
fi
install -d -m 755 /etc/letsencrypt/renewal-hooks/deploy
printf '%s\n' '#!/bin/sh' 'nginx -t && systemctl reload nginx' >/etc/letsencrypt/renewal-hooks/deploy/vpn-nginx
chmod 755 /etc/letsencrypt/renewal-hooks/deploy/vpn-nginx
certbot certonly --webroot -w /var/www/vpn-acme --cert-name "$cert" -d "$domain" \
    --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring
systemctl enable --now certbot.timer
sed -e "s/__DOMAIN__/$domain/g" -e "s/__CERT__/$cert/g" -e "s|__WS_PATH__|$ws_path|g" \
    deploy/vpn-miniapp.nginx | install_site vpn-miniapp

install -m 644 deploy/sing-box.service /etc/systemd/system/
for unit in vpn-miniapp vpn-manager; do
    sed "s|__ROOT__|$ROOT|g" "deploy/$unit.service" >"/etc/systemd/system/$unit.service"
done
systemctl daemon-reload
systemctl enable sing-box vpn-miniapp vpn-manager
systemctl restart sing-box
systemctl restart vpn-miniapp
curl -fsS --retry 10 --retry-delay 1 --retry-connrefused --resolve "$domain:443:127.0.0.1" \
    "https://$domain/api/health" >/dev/null
systemctl restart vpn-manager
sleep 3
for service in nginx sing-box vpn-miniapp vpn-manager; do
    systemctl is-active --quiet "$service" || die "Check journalctl -u $service"
done
if [[ -e .git && -z "$(git status --porcelain)" ]]; then
    git rev-parse HEAD > "$(git rev-parse --git-path vpn-applied)"
fi
echo "Ready: https://$domain — send /start to the bot"

#!/bin/bash
set -euo pipefail

APP_DIR="/opt/vpn-manager"
SRC_DIR="/root/vpn-manager"

id vpnmanager >/dev/null 2>&1 || useradd -r -s /bin/false vpnmanager

mkdir -p "${APP_DIR}/configs"
python3 -m venv "${APP_DIR}/venv"

rsync -a --exclude venv "${SRC_DIR}/" "${APP_DIR}/"
"${APP_DIR}/venv/bin/pip" install -q -r "${APP_DIR}/requirements.txt"

if [[ ! -f "${APP_DIR}/.env" ]]; then
  cp "${APP_DIR}/.env.example" "${APP_DIR}/.env"
fi

mkdir -p /etc/amnezia/amneziawg
chown -R root:vpnmanager /etc/amnezia/amneziawg
chmod 775 /etc/amnezia/amneziawg

cat > /etc/sudoers.d/vpnmanager <<'EOF'
vpnmanager ALL=(ALL) NOPASSWD: /usr/local/bin/awg, /usr/local/bin/awg-quick
EOF
chmod 440 /etc/sudoers.d/vpnmanager

chown -R vpnmanager:vpnmanager "${APP_DIR}"
chmod 775 "${APP_DIR}" "${APP_DIR}/configs"
touch "${APP_DIR}/vpn.db"
chown vpnmanager:vpnmanager "${APP_DIR}/vpn.db"

cat > /etc/systemd/system/vpn-manager.service <<EOF
[Unit]
Description=VPN Manager
After=network.target awg-quick@awg0.service
Wants=awg-quick@awg0.service

[Service]
User=vpnmanager
Group=vpnmanager
WorkingDirectory=${APP_DIR}
EnvironmentFile=${APP_DIR}/.env
ExecStart=${APP_DIR}/venv/bin/python main.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable vpn-manager

echo "Deployed to ${APP_DIR}. Set BOT_TOKEN in ${APP_DIR}/.env and run: systemctl restart vpn-manager"

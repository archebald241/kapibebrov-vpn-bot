#!/bin/bash
set -euo pipefail

AWG_DIR="/etc/amnezia/amneziawg"
AWG_CONF="${AWG_DIR}/awg0.conf"
SERVER_IP="${SERVER_IP:-201.34.145.252}"
SERVER_PORT="${SERVER_PORT:-51820}"
AWG_TOOLS_VERSION="${AWG_TOOLS_VERSION:-1.0.20260618-2}"
SWAP_SIZE="${SWAP_SIZE:-2G}"

ensure_swap() {
  if swapon --show | grep -q .; then
    echo "Swap already enabled"
    return
  fi
  if [[ ! -f /swapfile ]]; then
    echo "Creating ${SWAP_SIZE} swap file..."
    fallocate -l "${SWAP_SIZE}" /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
    chmod 600 /swapfile
    mkswap /swapfile
  fi
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  sysctl -w vm.swappiness=10 >/dev/null
}

install_awg_tools() {
  if command -v awg >/dev/null 2>&1; then
    echo "awg already installed"
    return
  fi

  tmpdir="$(mktemp -d)"
  curl -fsSL \
    "https://github.com/amnezia-vpn/amneziawg-tools/releases/download/v${AWG_TOOLS_VERSION}/ubuntu-22.04-amneziawg-tools.zip" \
    -o "${tmpdir}/awg-tools.zip"
  unzip -q "${tmpdir}/awg-tools.zip" -d "${tmpdir}"
  install -m 755 "${tmpdir}/ubuntu-22.04-amneziawg-tools/awg" /usr/local/bin/awg
  install -m 755 "${tmpdir}/ubuntu-22.04-amneziawg-tools/awg-quick" /usr/local/bin/awg-quick
  rm -rf "${tmpdir}"
}

install_amneziawg_go() {
  if command -v amneziawg-go >/dev/null 2>&1; then
    echo "amneziawg-go already installed"
    return
  fi

  rm -rf /tmp/amneziawg-go
  git clone --depth 1 https://github.com/amnezia-vpn/amneziawg-go.git /tmp/amneziawg-go

  # Low-memory build for small VPS
  export GOMAXPROCS=1
  export GOGC=50
  make -C /tmp/amneziawg-go
  install -m 755 /tmp/amneziawg-go/amneziawg-go /usr/local/bin/amneziawg-go
}

init_server_config() {
  mkdir -p "${AWG_DIR}"
  if [[ -f "${AWG_CONF}" ]]; then
    echo "Server config already exists: ${AWG_CONF}"
    return
  fi

  SERVER_PRIVATE="$(awg genkey)"
  cat > "${AWG_CONF}" <<EOF
[Interface]
Address = 10.8.0.1/24
ListenPort = ${SERVER_PORT}
PrivateKey = ${SERVER_PRIVATE}
Jc = 5
Jmin = 40
Jmax = 70
S1 = 30
S2 = 40
S3 = 50
S4 = 60
H1 = 123456
H2 = 234567
H3 = 345678
H4 = 456789
PostUp = iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE; iptables -A FORWARD -i awg0 -j ACCEPT; iptables -A FORWARD -o awg0 -j ACCEPT
PostDown = iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE; iptables -D FORWARD -i awg0 -j ACCEPT; iptables -D FORWARD -o awg0 -j ACCEPT
EOF

  id vpnmanager >/dev/null 2>&1 && chown root:vpnmanager "${AWG_CONF}" "${AWG_DIR}" || true
  chmod 775 "${AWG_DIR}"
  chmod 664 "${AWG_CONF}"
}

start_awg_service() {
  systemctl stop "amneziawg-go@${AWG_INTERFACE:-awg0}" 2>/dev/null || true
  systemctl disable "amneziawg-go@${AWG_INTERFACE:-awg0}" 2>/dev/null || true
  ip link del awg0 2>/dev/null || true

  cat > /etc/systemd/system/awg-quick@.service <<'EOF'
[Unit]
Description=AmneziaWG via awg-quick for %i
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/bin/awg-quick up %i
ExecStop=/usr/local/bin/awg-quick down %i
Environment=WG_QUICK_USERSPACE_IMPLEMENTATION=/usr/local/bin/amneziawg-go

[Install]
WantedBy=multi-user.target
EOF

  chmod 640 "${AWG_CONF}"
  systemctl daemon-reload
  systemctl enable "awg-quick@${AWG_INTERFACE:-awg0}"
  systemctl restart "awg-quick@${AWG_INTERFACE:-awg0}"
}

ensure_swap
install_awg_tools
install_amneziawg_go
init_server_config
start_awg_service

echo "AmneziaWG is up:"
awg show awg0

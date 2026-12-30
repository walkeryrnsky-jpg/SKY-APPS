#!/usr/bin/env bash
# SKY VPN — WireGuard gateway bootstrap (Ubuntu 22.04/24.04)
# Run only on a fresh VPS you control. Never commit generated keys.
set -euo pipefail
umask 077

if [[ ${EUID} -ne 0 ]]; then
  echo "Run as root: sudo bash gateway/bootstrap-wireguard.sh" >&2
  exit 1
fi
if [[ -z "${WG_PORT:-}" ]]; then WG_PORT=51820; fi
if [[ ! "$WG_PORT" =~ ^[0-9]+$ ]] || (( WG_PORT < 1 || WG_PORT > 65535 )); then
  echo "WG_PORT must be a valid UDP port." >&2; exit 1
fi
if [[ -z "${WG_ENDPOINT:-}" ]]; then
  echo "Set WG_ENDPOINT to this VPS public IPv4 address or DNS name." >&2
  exit 1
fi
if [[ ! "$WG_ENDPOINT" =~ ^[A-Za-z0-9.-]+$ ]]; then
  echo "WG_ENDPOINT must be a hostname or IPv4 address (no URL or port)." >&2
  exit 1
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y wireguard-tools nftables python3

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

WAN_IF="$(ip -4 route show default | awk 'NR==1 {print $5}')"
if [[ -z "$WAN_IF" ]]; then echo "Could not detect the default network interface." >&2; exit 1; fi

install -d -m 700 /etc/wireguard
if [[ ! -s /etc/wireguard/server.key ]]; then
  wg genkey > /etc/wireguard/server.key
fi
chmod 600 /etc/wireguard/server.key
SERVER_PRIVATE_KEY="$(cat /etc/wireguard/server.key)"
SERVER_PUBLIC_KEY="$(printf '%s' "$SERVER_PRIVATE_KEY" | wg pubkey)"

cat >/etc/sysctl.d/99-sky-vpn.conf <<'SYSCTL'
net.ipv4.ip_forward=1
net.ipv6.conf.all.forwarding=1
SYSCTL
sysctl --system >/dev/null

cat >/etc/wireguard/wg0.conf <<EOF
[Interface]
Address = 10.77.0.1/24
ListenPort = ${WG_PORT}
PrivateKey = ${SERVER_PRIVATE_KEY}
PostUp = nft add table ip skyvpn 2>/dev/null || true; nft 'add chain ip skyvpn postrouting { type nat hook postrouting priority srcnat; }' 2>/dev/null || true; nft add rule ip skyvpn postrouting oifname "${WAN_IF}" ip saddr 10.77.0.0/24 masquerade
PostDown = nft delete table ip skyvpn 2>/dev/null || true
EOF
chmod 600 /etc/wireguard/wg0.conf

systemctl enable --now wg-quick@wg0

# Install the local, root-only peer manager when it is shipped beside this script.
if [[ -f "${SCRIPT_DIR}/sky-vpn-peer.py" ]]; then
  install -o root -g root -m 700 "${SCRIPT_DIR}/sky-vpn-peer.py" /usr/local/sbin/sky-vpn-peer
  echo "Installed local peer manager: /usr/local/sbin/sky-vpn-peer"
else
  echo "Peer manager not found beside bootstrap script; install gateway/sky-vpn-peer.py separately."
fi

# Install the local usage collector and systemd unit when both are shipped beside
# this bootstrap script. It only records counters locally; it does not send data
# to the control plane or enforce remote quota commands yet.
if [[ -f "${SCRIPT_DIR}/sky-vpn-usage-agent.py" && -f "${SCRIPT_DIR}/sky-vpn-usage-agent.service" ]]; then
  install -o root -g root -m 700 "${SCRIPT_DIR}/sky-vpn-usage-agent.py" /usr/local/sbin/sky-vpn-usage-agent.py
  install -o root -g root -m 644 "${SCRIPT_DIR}/sky-vpn-usage-agent.service" /etc/systemd/system/sky-vpn-usage-agent.service
  install -d -o root -g root -m 700 /var/lib/sky-vpn
  systemctl daemon-reload
  systemctl enable --now sky-vpn-usage-agent.service
  echo "Installed and started local usage collector."
else
  echo "Usage collector files not found beside bootstrap script; install them separately."
fi

# Install the signed sender but leave its timer disabled until real secrets,
# gateway identity, and the deployed HTTPS endpoint are configured by an operator.
if [[ -f "${SCRIPT_DIR}/sky-vpn-usage-sender.py" && -f "${SCRIPT_DIR}/sky-vpn-usage-sender.service" && -f "${SCRIPT_DIR}/sky-vpn-usage-sender.timer" ]]; then
  install -o root -g root -m 700 "${SCRIPT_DIR}/sky-vpn-usage-sender.py" /usr/local/sbin/sky-vpn-usage-sender.py
  install -o root -g root -m 644 "${SCRIPT_DIR}/sky-vpn-usage-sender.service" /etc/systemd/system/sky-vpn-usage-sender.service
  install -o root -g root -m 644 "${SCRIPT_DIR}/sky-vpn-usage-sender.timer" /etc/systemd/system/sky-vpn-usage-sender.timer
  install -d -o root -g root -m 700 /etc/sky-vpn
  if [[ -f "${SCRIPT_DIR}/gateway.env.example" && ! -f /etc/sky-vpn/gateway.env ]]; then
    install -o root -g root -m 600 "${SCRIPT_DIR}/gateway.env.example" /etc/sky-vpn/gateway.env.example
  fi
  systemctl daemon-reload
  echo "Installed signed usage sender. Configure /etc/sky-vpn/gateway.env before enabling its timer."
else
  echo "Usage sender files not found beside bootstrap script; install them separately."
fi

# Install the command worker and timer, but never enable remote revocation until
# the backend migration, gateway identity and HMAC secrets are configured.
if [[ -f "${SCRIPT_DIR}/sky-vpn-command-worker.py" && -f "${SCRIPT_DIR}/sky-vpn-command-worker.service" && -f "${SCRIPT_DIR}/sky-vpn-command-worker.timer" ]]; then
  install -o root -g root -m 700 "${SCRIPT_DIR}/sky-vpn-command-worker.py" /usr/local/sbin/sky-vpn-command-worker.py
  install -o root -g root -m 644 "${SCRIPT_DIR}/sky-vpn-command-worker.service" /etc/systemd/system/sky-vpn-command-worker.service
  install -o root -g root -m 644 "${SCRIPT_DIR}/sky-vpn-command-worker.timer" /etc/systemd/system/sky-vpn-command-worker.timer
  systemctl daemon-reload
  echo "Installed gateway command worker. Configure gateway.env before enabling its timer."
else
  echo "Command worker files not found beside bootstrap script; install them separately."
fi
echo
echo "SKY VPN WireGuard interface is installed and started."
echo "Public key: ${SERVER_PUBLIC_KEY}"
echo "Endpoint: ${WG_ENDPOINT}:${WG_PORT}/udp"
echo "WAN interface: ${WAN_IF}"
echo
echo "NEXT: allow UDP ${WG_PORT} in the VPS provider firewall and host firewall."
echo "No client peers have been created. Do not call this a working customer VPN yet."
echo "Keep /etc/wireguard/server.key and wg0.conf private; never upload them to GitHub."

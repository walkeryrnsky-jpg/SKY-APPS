# SKY VPN gateway bootstrap

This directory contains the first server-side setup step for a VPS that SKY APPS owns and controls.

## Before running
- Provision an Ubuntu 22.04 or 24.04 VPS with a public IPv4 address.
- Confirm the hosting provider permits VPN traffic and provides enough monthly transfer.
- Configure provider-side firewall access for the chosen UDP port (default 51820).
- Make sure the VPS is reachable from Kalabo over both Airtel and MTN; do not assume a Johannesburg route is best.
- SSH into the VPS as an administrator and review the script before running it.

## Install WireGuard
Copy this directory to the VPS, then run:

```bash
sudo WG_ENDPOINT=your-vps-public-ip-or-dns bash gateway/bootstrap-wireguard.sh
```

Optional port override:

```bash
sudo WG_ENDPOINT=your-vps-public-ip-or-dns WG_PORT=51820 bash gateway/bootstrap-wireguard.sh
```

The script installs WireGuard tools, enables IPv4/IPv6 forwarding, creates a private server key under /etc/wireguard, and starts wg0. It prints only the public key.

## Not yet a customer-ready VPN
This bootstrap does not create client peers, authenticate users, meter traffic per account, enforce package quotas, or issue Android configurations. Those are the next engineering tasks. Do not share server private keys or client configs in GitHub, screenshots, or chat.

## Kalabo acceptance tests
Before selecting this gateway for production, test from Kalabo on Airtel and MTN at morning, afternoon, and evening:
- UDP reachability and successful WireGuard handshake
- Round-trip latency and packet loss
- Sustained download and upload throughput
- Stability under a longer session
- Data accounting accuracy at the gateway

A gateway may be reachable throughout Zambia but carrier routing and local coverage differ. Never promise identical speeds nationwide based only on a server location.

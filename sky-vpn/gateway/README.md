# SKY VPN gateway — peer provisioning and usage collection

## WireGuard gateway setup

The bootstrap installs WireGuard and, when shipped beside it, the local peer manager and usage collector. Run only on a fresh Ubuntu VPS you control, after reviewing the script and configuring the VPS provider firewall.

```bash
sudo WG_ENDPOINT=YOUR_VPS_PUBLIC_IP WG_PORT=51820 bash bootstrap-wireguard.sh
```

Allow the configured UDP port in the VPS provider firewall. Keep generated server keys private.

## Client key ownership and peer manager

The Android device must generate its own WireGuard private/public key pair locally. Send only the public key to the trusted provisioning backend. The private key must never be sent to the gateway, Cloudflare, Supabase, GitHub, logs, or support chat.

Root-only peer commands:

```bash
sudo sky-vpn-peer add --device-id device_opaque_id --public-key CLIENT_PUBLIC_KEY
sudo sky-vpn-peer list
sudo sky-vpn-peer revoke --device-id device_opaque_id
```

The peer manager assigns an address from 10.77.0.0/24, updates wg0.conf, applies the peer change with wg syncconf, and keeps root-only metadata in /etc/wireguard/sky-vpn-peers.json. It is a local CLI, not an internet-facing API.

## Stage 10: local usage collector

The new sky-vpn-usage-agent.py reads wg show wg0 dump every 15 seconds and matches WireGuard public keys to the local peer registry. It maintains persistent per-device cumulative RX/TX totals and monotonically increasing sequence numbers. Each changed snapshot is written to a durable pending-event queue in:

```text
/var/lib/sky-vpn/usage-state.json
```

The file and lock are root-only. State writes are atomic. If WireGuard counters reset after a peer/interface restart, the collector starts a new raw-counter epoch while preserving the previously accumulated totals. It refuses to overwrite malformed state or silently accept a changed public key for an existing device ID.

Useful local commands:

```bash
sudo systemctl status sky-vpn-usage-agent
sudo systemctl restart sky-vpn-usage-agent
sudo sky-vpn-usage-agent.py --once
sudo sky-vpn-usage-agent.py --print-pending
sudo sky-vpn-usage-agent.py --ack-event EVENT_UUID
```

Only acknowledge an event after a trusted sender has received a confirmed successful response from the authenticated control plane. Do not manually delete or edit the usage state file.

## Important: this is collection, not remote enforcement

Stage 10 is a local collector only. It does not send events over the internet, authenticate the gateway to Supabase, consume revoke commands, or disconnect a peer when a quota is reached. The pending queue will grow while reports are not being delivered. Do not enable this service for a production customer gateway until the authenticated sender, retry/acknowledgement flow, and gateway command worker are implemented and tested.

The database ingestion routine expects event_id, device_id, sequence, cumulative rx_total_bytes, cumulative tx_total_bytes, and observed_at. The sender must authenticate the gateway independently before invoking the privileged database routine. Never place a Supabase service-role key or gateway secret in this script, Android app, browser code, or GitHub.

## Operational limitations and release gates

- If a peer is removed before its last counters are collected, its final unreported counters may be lost. The future revoke workflow must collect/flush final usage before deleting the peer.
- If the peer registry is manually edited or a public key is replaced, stop the collector and reconcile its state deliberately; do not reset totals casually.
- Back up /etc/wireguard/wg0.conf, /etc/wireguard/sky-vpn-peers.json, and /var/lib/sky-vpn/usage-state.json together.
- The bootstrap's simple IPv4 NAT setup is not yet proof of production-ready IPv6 leak protection. DNS, IPv6 routing/firewall, gateway health checks, and reconnect behavior still require dedicated testing.
- Payments remain disabled. Only K1 = 1 GB for 1 day is confirmed.
- No VPS has been provisioned or tested as part of this repository change.

## Kalabo / nationwide field tests

Do not select a gateway based only on a Lusaka test. Measure latency, packet loss, sustained throughput, reconnect behavior, DNS and IPv4/IPv6 leak protection from Kalabo using both Airtel and MTN before selecting a production gateway.

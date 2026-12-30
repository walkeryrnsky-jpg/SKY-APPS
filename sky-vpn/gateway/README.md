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


## Stage 11: signed usage delivery

The control-plane endpoint is `/api/gateway/usage`. It accepts one event at a time over HTTPS and authenticates the gateway with an HMAC-SHA256 signature over:

```text
unix_timestamp + newline + exact_request_body
```

Headers are `X-SKY-Gateway-ID`, `X-SKY-Timestamp`, and `X-SKY-Signature`. Requests older than five minutes are rejected. The endpoint checks the gateway identity and event shape, then calls the privileged Supabase RPC using a server-side service-role secret. The SQL routine also verifies that the device belongs to that gateway. The service-role key never belongs on the VPS or in GitHub.

Configure these Cloudflare Pages secrets/environment variables in the production environment:
- `SKY_GATEWAY_ID`: the UUID of the gateway row in `sky_vpn_gateways`.
- `SKY_GATEWAY_HMAC_SECRET`: a unique random secret of at least 32 characters for this gateway.
- `SUPABASE_URL`: HTTPS project URL.
- `SUPABASE_SERVICE_ROLE_KEY`: server-side Supabase service-role key. Never expose it to browser code or Android.

Configure `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` as secrets, not ordinary client-visible variables. Deploy the Pages Functions from the repository branch after applying the reviewed database migration.

On the gateway, copy the example environment file and edit it locally:

```bash
sudo install -o root -g root -m 600 gateway.env.example /etc/sky-vpn/gateway.env
sudo nano /etc/sky-vpn/gateway.env
```

Set:
- `SKY_USAGE_INGEST_URL=https://YOUR_PAGES_DOMAIN/api/gateway/usage`
- `SKY_GATEWAY_ID`: same gateway UUID as Cloudflare.
- `SKY_GATEWAY_HMAC_SECRET`: same secret as Cloudflare.

Then enable scheduled delivery:

```bash
sudo systemctl enable --now sky-vpn-usage-sender.timer
sudo systemctl list-timers sky-vpn-usage-sender.timer
sudo journalctl -u sky-vpn-usage-sender.service -n 50 --no-pager
```

The sender transmits queued events and removes an event from the local queue only after the endpoint confirms acceptance or an idempotent duplicate. Failed delivery leaves the event queued for retry. The sender timer is deliberately not enabled automatically by bootstrap; configure the real Cloudflare secrets and gateway values first.

## Stage 11 security and deployment boundary

The HMAC secret is shared by the one gateway and its Cloudflare endpoint. Use a different random secret per gateway and rotate it if the VPS is compromised. HMAC proves possession of the gateway secret; it does not replace host hardening, firewalling, monitoring, or TLS.

The ingestion endpoint records usage and queues a revoke command in Supabase. It does not yet poll or execute that command on the gateway. Quota and expiry detection are therefore recorded, but a live peer is not automatically disconnected by Stage 11. A separate authenticated command-polling worker is still required.

The endpoint depends on the Stage 9 SQL migration being applied, the Cloudflare Pages Function being deployed, and the four server-side environment variables being configured. None of those external deployment steps is completed merely by committing these files. Do not send real customer traffic until the full path is tested end-to-end.


## Stage 12: authenticated remote revoke commands

The Cloudflare Pages Function `/api/gateway/commands` uses the same gateway HMAC authentication as the usage endpoint. The gateway can request pending commands with `{"action":"poll"}`, and then acknowledge a completed revoke with `{"action":"complete","command_id":"..."}`. Failed local execution can be returned to the pending queue with `{"action":"retry","command_id":"..."}`.

The endpoint selects only commands assigned to the authenticated gateway and claims each command by changing `pending` to `processing` with a conditional update. Only the process that successfully claims the row receives it. The endpoint never accepts a client-supplied gateway ID as authority; it uses the ID authenticated by the HMAC header.

The local worker invokes the root-only `sky-vpn-peer revoke` command. Peer revocation is idempotent for a retry after the peer has already been removed, which protects the case where the WireGuard change succeeded but the HTTPS acknowledgement failed.

The gateway environment file now also needs:
- `SKY_COMMANDS_URL=https://YOUR_PAGES_DOMAIN/api/gateway/commands`

It uses the same `SKY_GATEWAY_ID` and `SKY_GATEWAY_HMAC_SECRET` as usage delivery. The bootstrap script installs the worker and its systemd timer but does not enable the timer automatically. After the SQL migration is applied, the Pages Functions are deployed, the gateway row and device assignments are correct, and the root-only environment file is configured, enable it:

```bash
sudo systemctl enable --now sky-vpn-command-worker.timer
sudo systemctl list-timers sky-vpn-command-worker.timer
sudo journalctl -u sky-vpn-command-worker.service -n 50 --no-pager
```

A completed command means the peer manager confirmed that the peer is absent from the active WireGuard configuration. It is not a guarantee that all packets already in flight have vanished. Failed commands are returned to pending when possible and retried on the next poll. Investigate persistent failures rather than leaving a device indefinitely connected.

Do not enable this timer on a production gateway until the full signed request path has been tested against the intended Supabase project and Cloudflare deployment.


## Stage 13: command leases and crash recovery

Apply `database/003_gateway_command_leases.sql` after migrations 001 and 002. It adds a five-minute processing lease and an attempt counter to gateway commands. The command endpoint now claims work through the database function `sky_vpn_claim_gateway_commands`, which uses row locks with `SKIP LOCKED` so two pollers cannot claim the same command concurrently.

If a gateway crashes after claiming a command, the command becomes eligible for a new claim after its five-minute lease expires. Successful completion and explicit retry clear the lease. This reduces the chance of a command remaining stuck forever in `processing`.

The dedicated Supabase project `SKY-VPN` now exists and is healthy in `eu-west-1`. Migrations 001–004 have been applied and verified there (project ref `ioolwrukacxerdrqpgle`). Keep all SKY VPN customer data in this dedicated project; do not use ZEDWESTMUSIC or SKY-MUSE-AI. The Kalabo test gateway row exists but still has no VPS endpoint, port, or WireGuard public key. The VPS and live tunnel are not yet deployed.

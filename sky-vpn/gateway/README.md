# SKY VPN gateway — peer provisioning foundation

The gateway bootstrap installs WireGuard. The peer manager in this directory adds and revokes individual client peers without ever receiving a client private key.

## Install on the VPS

When `bootstrap-wireguard.sh` and `sky-vpn-peer.py` are in the same directory on the VPS, the bootstrap installs the peer manager automatically at `/usr/local/sbin/sky-vpn-peer`. If you installed only the bootstrap script, copy the peer manager separately with:

```bash
sudo install -o root -g root -m 700 sky-vpn-peer.py /usr/local/sbin/sky-vpn-peer
```

Python 3, WireGuard tools and an already-running `wg0` interface are required.

## Client key ownership

The Android device must generate its own WireGuard private/public key pair locally. Send only the public key to the trusted provisioning backend. The private key must never be sent to the gateway, Cloudflare, Supabase, GitHub, logs, or support chat.

## Root-only commands

Add a peer (the ID should be an opaque server-generated device ID, not a phone number):

```bash
sudo sky-vpn-peer add --device-id device_opaque_id --public-key CLIENT_PUBLIC_KEY
```

Example successful output:

```json
{"ok":true,"existing":false,"device_id":"device_opaque_id","peer_ip":"10.77.0.2"}
```

Repeat the same command to confirm an already provisioned device; it is idempotent. Reusing the ID with a different public key is rejected.

List devices (private keys are never shown):

```bash
sudo sky-vpn-peer list
```

Revoke a device immediately:

```bash
sudo sky-vpn-peer revoke --device-id device_opaque_id
```

## Safety and limitations

- The manager is a local CLI, not a public HTTP service. Do not expose it directly to the internet.
- Run as root on the gateway only. It uses a file lock to serialize changes.
- It validates public keys, allocates unique addresses from `10.77.0.0/24`, updates `wg0.conf` atomically, and applies changes with `wg syncconf`.
- Peer metadata is stored in `/etc/wireguard/sky-vpn-peers.json` with root-only permissions. It contains public keys and IPs, not private keys.
- Back up `/etc/wireguard/wg0.conf` and peer state together. Do not manually edit peer sections while the manager is in use.
- This does not yet authenticate customer entitlements, provide a remote management API, enforce data quotas, or issue client configs. Those remain server-side integration tasks.
- Payments remain disabled. The only confirmed test offer remains K1 = 1 GB for 1 day.

## Kalabo field-test gate

Before customer release, integrate this local manager behind an authenticated backend, then test actual handshakes, routing, DNS, IPv4/IPv6 leak protection, revocation, quota enforcement, and throughput on both Airtel and MTN in Kalabo.

#!/usr/bin/env python3
"""Root-only SKY VPN WireGuard peer manager.

Clients generate their own private keys. This tool accepts only the client's
public key, assigns a unique /32 address, and adds/removes that peer on wg0.
It exposes no network listener and stores no client private keys.
"""
import argparse
import base64
import fcntl
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

WG_DIR = Path("/etc/wireguard")
CONFIG = WG_DIR / "wg0.conf"
STATE = WG_DIR / "sky-vpn-peers.json"
LOCK = WG_DIR / "sky-vpn-peers.lock"
NETWORK = ipaddress.ip_network("10.77.0.0/24")
SERVER_IP = ipaddress.ip_address("10.77.0.1")
DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PUBKEY_RE = re.compile(r"^[A-Za-z0-9+/]{43}=$")


def fail(message):
    raise RuntimeError(message)


def run(args, *, input_text=None):
    result = subprocess.run(args, input=input_text, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        fail(result.stderr.strip() or f"Command failed: {args[0]}")
    return result.stdout


def validate_public_key(value):
    if not PUBKEY_RE.fullmatch(value):
        fail("Client public key is not valid WireGuard base64.")
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception:
        fail("Client public key is not valid base64.")
    if len(raw) != 32:
        fail("WireGuard public keys must decode to exactly 32 bytes.")


def require_root_and_interface():
    if os.geteuid() != 0:
        fail("Run this command as root.")
    if not CONFIG.is_file():
        fail("Missing /etc/wireguard/wg0.conf. Install the gateway first.")
    run(["wg", "show", "wg0"])


def load_state():
    if not STATE.exists():
        return {}
    try:
        data = json.loads(STATE.read_text())
    except Exception:
        fail("Peer state file is unreadable; refusing to change the gateway.")
    if not isinstance(data, dict):
        fail("Peer state file has an invalid format.")
    return data


def save_state(data):
    fd, name = tempfile.mkstemp(prefix=".sky-vpn-peers.", dir=str(WG_DIR))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, STATE)
        os.chmod(STATE, 0o600)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def live_peer_ips():
    output = run(["wg", "show", "wg0", "allowed-ips"])
    used = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        for value in fields[1:]:
            for item in value.split(","):
                try:
                    used.add(ipaddress.ip_interface(item).ip)
                except ValueError:
                    pass
    return used


def allocate_ip(state):
    used = {SERVER_IP}
    for item in state.values():
        try:
            used.add(ipaddress.ip_address(item["ip"]))
        except Exception:
            fail("Peer state contains an invalid IP address.")
    used.update(live_peer_ips())
    for candidate in NETWORK.hosts():
        if candidate not in used:
            return candidate
    fail("The 10.77.0.0/24 peer address pool is exhausted.")


def peer_blocks(config_text):
    lines = config_text.splitlines()
    blocks = []
    start = None
    for index, line in enumerate(lines):
        if line.strip().lower() == "[peer]":
            if start is not None:
                blocks.append((start, index, lines[start:index]))
            start = index
        elif line.strip().lower() == "[interface]" and start is not None:
            blocks.append((start, index, lines[start:index]))
            start = None
    if start is not None:
        blocks.append((start, len(lines), lines[start:]))
    return blocks


def key_from_block(lines):
    for line in lines:
        match = re.match(r"^\s*PublicKey\s*=\s*(\S+)\s*$", line, re.I)
        if match:
            return match.group(1)
    return None


def write_and_sync(new_text, old_text):
    fd, name = tempfile.mkstemp(prefix=".wg0.conf.", dir=str(WG_DIR))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(new_text.rstrip() + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, CONFIG)
        os.chmod(CONFIG, 0o600)
        try:
            stripped = run(["wg-quick", "strip", "wg0"])
            sync_fd, sync_name = tempfile.mkstemp(prefix=".wg-sync.", dir=str(WG_DIR))
            try:
                os.fchmod(sync_fd, 0o600)
                with os.fdopen(sync_fd, "w") as stream:
                    stream.write(stripped)
                run(["wg", "syncconf", "wg0", sync_name])
            finally:
                if os.path.exists(sync_name):
                    os.unlink(sync_name)
        except Exception:
            rollback_fd, rollback_name = tempfile.mkstemp(prefix=".wg-rollback.", dir=str(WG_DIR))
            try:
                os.fchmod(rollback_fd, 0o600)
                with os.fdopen(rollback_fd, "w") as stream:
                    stream.write(old_text)
                os.replace(rollback_name, CONFIG)
                os.chmod(CONFIG, 0o600)
                old_stripped = run(["wg-quick", "strip", "wg0"])
                rollback_sync_fd, rollback_sync_name = tempfile.mkstemp(prefix=".wg-rollback-sync.", dir=str(WG_DIR))
                try:
                    os.fchmod(rollback_sync_fd, 0o600)
                    with os.fdopen(rollback_sync_fd, "w") as stream:
                        stream.write(old_stripped)
                    run(["wg", "syncconf", "wg0", rollback_sync_name])
                finally:
                    if os.path.exists(rollback_sync_name):
                        os.unlink(rollback_sync_name)
            finally:
                if os.path.exists(rollback_name):
                    os.unlink(rollback_name)
            raise
    finally:
        if os.path.exists(name):
            os.unlink(name)


def add_peer(device_id, public_key):
    if not DEVICE_ID_RE.fullmatch(device_id):
        fail("Device ID must be 1-64 letters, digits, underscores or hyphens.")
    validate_public_key(public_key)
    state = load_state()
    if device_id in state:
        existing = state[device_id]
        if existing.get("public_key") == public_key:
            print(json.dumps({"ok": True, "existing": True,
                              "device_id": device_id, "peer_ip": existing["ip"]}))
            return
        fail("This device ID already exists with a different public key. Revoke it first.")
    for other_id, item in state.items():
        if item.get("public_key") == public_key:
            fail(f"This public key is already assigned to device {other_id}.")
    address = allocate_ip(state)
    old_text = CONFIG.read_text()
    new_text = old_text.rstrip() + (
        "\n\n[Peer]\n"
        f"PublicKey = {public_key}\n"
        f"AllowedIPs = {address}/32\n"
    )
    write_and_sync(new_text, old_text)
    state[device_id] = {"public_key": public_key, "ip": str(address)}
    try:
        save_state(state)
    except Exception:
        write_and_sync(old_text, new_text)
        raise
    print(json.dumps({"ok": True, "existing": False,
                      "device_id": device_id, "peer_ip": str(address)}))


def revoke_peer(device_id):
    if not DEVICE_ID_RE.fullmatch(device_id):
        fail("Device ID must be 1-64 letters, digits, underscores or hyphens.")
    state = load_state()
    item = state.get(device_id)
    if not item:
        # A retry may arrive after the peer was removed but before the remote
        # command acknowledgement succeeded. Treat that state as idempotently
        # revoked; do not touch unrelated peers.
        print(json.dumps({"ok": True, "revoked": True,
                          "device_id": device_id, "already_absent": True}))
        return
    public_key = item.get("public_key")
    old_text = CONFIG.read_text()
    lines = old_text.splitlines()
    blocks = peer_blocks(old_text)
    remove_range = None
    for start, end, block in blocks:
        if key_from_block(block) == public_key:
            remove_range = (start, end)
            break
    if remove_range is None:
        fail("Peer exists in state but not in wg0.conf; refusing an unsafe revoke.")
    start, end = remove_range
    new_lines = lines[:start] + lines[end:]
    new_text = "\n".join(new_lines).rstrip() + "\n"
    write_and_sync(new_text, old_text)
    del state[device_id]
    try:
        save_state(state)
    except Exception:
        write_and_sync(old_text, new_text)
        raise
    print(json.dumps({"ok": True, "revoked": True, "device_id": device_id}))


def list_peers():
    state = load_state()
    # Public keys are intentionally omitted from routine output.
    print(json.dumps([
        {"device_id": device_id, "peer_ip": item.get("ip")}
        for device_id, item in sorted(state.items())
    ], indent=2))


def main():
    parser = argparse.ArgumentParser(description="SKY VPN gateway peer manager")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Add or idempotently confirm a client public key")
    add.add_argument("--device-id", required=True)
    add.add_argument("--public-key", required=True)
    revoke = commands.add_parser("revoke", help="Remove a device peer")
    revoke.add_argument("--device-id", required=True)
    commands.add_parser("list", help="List device IDs and assigned peer IPs")
    args = parser.parse_args()

    try:
        require_root_and_interface()
        WG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        with LOCK.open("a+") as lock:
            os.chmod(LOCK, 0o600)
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            if args.command == "add":
                add_peer(args.device_id, args.public_key)
            elif args.command == "revoke":
                revoke_peer(args.device_id)
            else:
                list_peers()
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

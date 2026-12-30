#!/usr/bin/env python3
"""SKY VPN local WireGuard usage collector.

Reads cumulative WireGuard counters and stores durable, sequenced snapshots in
one root-only state file. It deliberately has no network client and cannot
authenticate itself to the control plane; a separately reviewed sender is
required before snapshots can leave the gateway.
"""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

WG_INTERFACE = "wg0"
PEER_STATE = Path("/etc/wireguard/sky-vpn-peers.json")
DEFAULT_STATE = Path("/var/lib/sky-vpn/usage-state.json")
DEFAULT_LOCK = Path("/run/lock/sky-vpn-usage-agent.lock")


def fail(message):
    raise RuntimeError(message)


def atomic_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = __import__("tempfile").mkstemp(prefix=".sky-vpn-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        os.chmod(path, 0o600)
        dir_fd = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except Exception:
        fail(f"Cannot parse state file {path}; refusing to overwrite it.")


def wg_counters():
    result = subprocess.run(
        ["wg", "show", WG_INTERFACE, "dump"], text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if result.returncode:
        fail(result.stderr.strip() or "Unable to read WireGuard counters.")
    counters = {}
    lines = result.stdout.splitlines()
    for line in lines[1:]:  # First line describes the interface, not a peer.
        fields = line.split("\t")
        if len(fields) != 8:
            fail("Unexpected WireGuard dump format; refusing partial accounting.")
        public_key = fields[0]
        try:
            rx = int(fields[5])
            tx = int(fields[6])
        except ValueError:
            fail("WireGuard returned a non-numeric transfer counter.")
        if rx < 0 or tx < 0:
            fail("WireGuard returned a negative transfer counter.")
        counters[public_key] = (rx, tx)
    return counters


def collect(state_path):
    peers = read_json(PEER_STATE, {})
    if not isinstance(peers, dict):
        fail("Peer registry has an invalid structure.")
    state = read_json(state_path, {"devices": {}, "pending": []})
    if not isinstance(state, dict) or not isinstance(state.get("devices"), dict) or not isinstance(state.get("pending"), list):
        fail("Usage state has an invalid structure.")
    counters = wg_counters()
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    known_keys = set()

    for device_id, peer in peers.items():
        if not isinstance(peer, dict):
            fail("Peer registry contains an invalid peer record.")
        public_key = peer.get("public_key")
        if not isinstance(public_key, str) or not public_key:
            fail(f"Peer {device_id} has no public key; refusing to skip accounting.")
        if public_key in known_keys:
            fail("Peer registry maps one public key to multiple devices.")
        known_keys.add(public_key)
        raw_rx, raw_tx = counters.get(public_key, (0, 0))
        cursor = state["devices"].get(device_id, {
            "public_key": public_key, "last_raw_rx": 0, "last_raw_tx": 0,
            "total_rx": 0, "total_tx": 0, "sequence": 0
        })
        if cursor.get("public_key") != public_key:
            fail(f"Public key changed for {device_id}; manual usage-state reconciliation required.")
        previous_rx = int(cursor["last_raw_rx"])
        previous_tx = int(cursor["last_raw_tx"])
        total_rx = int(cursor["total_rx"])
        total_tx = int(cursor["total_tx"])

        # WireGuard counters reset when a peer is removed/re-added or wg0 restarts.
        # Preserve already-accounted totals and add the new counter epoch.
        total_rx += raw_rx if raw_rx < previous_rx else raw_rx - previous_rx
        total_tx += raw_tx if raw_tx < previous_tx else raw_tx - previous_tx
        changed = (raw_rx != previous_rx or raw_tx != previous_tx or cursor["sequence"] == 0)
        sequence = int(cursor["sequence"])
        if changed:
            sequence += 1
            event = {
                "event_id": str(uuid.uuid4()),
                "device_id": device_id,
                "sequence": sequence,
                "rx_total_bytes": total_rx,
                "tx_total_bytes": total_tx,
                "observed_at": now
            }
            state["pending"].append(event)

        state["devices"][device_id] = {
            "public_key": public_key,
            "last_raw_rx": raw_rx,
            "last_raw_tx": raw_tx,
            "total_rx": total_rx,
            "total_tx": total_tx,
            "sequence": sequence
        }

    atomic_write(state_path, state)
    return len(state["pending"])


def main():
    parser = argparse.ArgumentParser(description="SKY VPN local WireGuard usage collector")
    parser.add_argument("--state-file", default=str(DEFAULT_STATE))
    parser.add_argument("--lock-file", default=str(DEFAULT_LOCK))
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--print-pending", action="store_true")
    parser.add_argument("--ack-event")
    args = parser.parse_args()

    if os.geteuid() != 0:
        fail("Run this collector as root.")
    state_path = Path(args.state_file)
    lock_path = Path(args.lock_file)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        state = read_json(state_path, {"devices": {}, "pending": []})

        if args.print_pending:
            print(json.dumps(state.get("pending", []), separators=(",", ":")))
            return 0
        if args.ack_event:
            before = len(state.get("pending", []))
            state["pending"] = [e for e in state.get("pending", []) if e.get("event_id") != args.ack_event]
            if len(state["pending"]) == before:
                fail("Pending event ID was not found; nothing acknowledged.")
            atomic_write(state_path, state)
            print(json.dumps({"ok": True, "pending": len(state["pending"])}))
            return 0

        if args.interval < 5 or args.interval > 3600:
            fail("Interval must be between 5 and 3600 seconds.")
        while True:
            pending = collect(state_path)
            print(json.dumps({"ok": True, "pending_events": pending, "observed_at": datetime.now(timezone.utc).isoformat()}), flush=True)
            if args.once:
                return 0
            time.sleep(args.interval)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        sys.exit(1)

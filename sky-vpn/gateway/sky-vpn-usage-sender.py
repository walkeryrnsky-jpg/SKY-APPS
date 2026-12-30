#!/usr/bin/env python3
"""Signed sender for durable SKY VPN usage events.

Requires Python 3 standard library only. Gateway ID and HMAC secret are loaded
from a root-only environment file; no credentials are stored in this repository.
"""
import fcntl
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE = Path("/var/lib/sky-vpn/usage-state.json")
LOCK = Path("/run/lock/sky-vpn-usage-sender.lock")
URL = os.environ.get("SKY_USAGE_INGEST_URL", "")
GATEWAY_ID = os.environ.get("SKY_GATEWAY_ID", "")
SECRET = os.environ.get("SKY_GATEWAY_HMAC_SECRET", "")


def fail(message):
    raise RuntimeError(message)


def atomic_write(path, value):
    import tempfile
    fd, name = tempfile.mkstemp(prefix=".sky-vpn-send-", dir=str(path.parent))
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        os.chmod(path, 0o600)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def send(event):
    raw = json.dumps(event, separators=(",", ":"), sort_keys=True)
    timestamp = str(int(time.time()))
    message = timestamp + "\n" + raw
    signature = hmac.new(SECRET.encode(), message.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        URL, data=raw.encode(),
        headers={
            "Content-Type": "application/json",
            "X-SKY-Gateway-ID": GATEWAY_ID,
            "X-SKY-Timestamp": timestamp,
            "X-SKY-Signature": signature
        },
        method="POST"
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        if response.status != 200:
            fail("Usage endpoint returned a non-success status.")
        result = json.loads(response.read(8192).decode())
    if result.get("ok") is not True or not (result.get("accepted") is True or result.get("duplicate") is True):
        fail("Usage endpoint did not confirm event acceptance.")
    return result


def main():
    if os.geteuid() != 0:
        fail("Run as root.")
    if not URL.startswith("https://") or not GATEWAY_ID or len(SECRET) < 32:
        fail("Set HTTPS SKY_USAGE_INGEST_URL, SKY_GATEWAY_ID and a 32+ character SKY_GATEWAY_HMAC_SECRET.")
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+") as lock:
        os.chmod(LOCK, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            state = json.loads(STATE.read_text())
        except Exception:
            fail("Cannot read usage state; refusing to discard pending events.")
        pending = state.get("pending")
        if not isinstance(pending, list):
            fail("Usage pending queue has invalid format.")
        sent = 0
        for event in list(pending):
            try:
                result = send(event)
            except urllib.error.HTTPError as error:
                fail("Usage endpoint rejected delivery with HTTP " + str(error.code) + "; pending event retained.")
            except Exception as error:
                fail("Delivery failed; pending event retained: " + str(error))
            state["pending"] = [item for item in state["pending"] if item.get("event_id") != event.get("event_id")]
            atomic_write(STATE, state)
            sent += 1
            print(json.dumps({"sent": sent, "duplicate": result.get("duplicate", False)}), flush=True)
        print(json.dumps({"ok": True, "sent": sent, "pending": len(state["pending"])}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        sys.exit(1)

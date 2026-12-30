#!/usr/bin/env python3
"""Poll authenticated SKY VPN revoke commands and remove local WireGuard peers."""
import fcntl
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LOCK = Path("/run/lock/sky-vpn-command-worker.lock")
URL = os.environ.get("SKY_COMMANDS_URL", "")
GATEWAY_ID = os.environ.get("SKY_GATEWAY_ID", "")
SECRET = os.environ.get("SKY_GATEWAY_HMAC_SECRET", "")
PEER_TOOL = "/usr/local/sbin/sky-vpn-peer"


def request(body):
    raw = json.dumps(body, separators=(",", ":"), sort_keys=True)
    timestamp = str(int(time.time()))
    signature = hmac.new(SECRET.encode(), (timestamp + "\n" + raw).encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(URL, data=raw.encode(), method="POST", headers={
        "Content-Type": "application/json",
        "X-SKY-Gateway-ID": GATEWAY_ID,
        "X-SKY-Timestamp": timestamp,
        "X-SKY-Signature": signature
    })
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError("Command endpoint returned HTTP " + str(response.status))
        data = json.loads(response.read(16384).decode())
    if data.get("ok") is not True:
        raise RuntimeError("Command endpoint did not confirm the action")
    return data


def main():
    if os.geteuid() != 0:
        raise RuntimeError("Run command worker as root.")
    if not URL.startswith("https://") or not GATEWAY_ID or len(SECRET) < 32:
        raise RuntimeError("Set HTTPS SKY_COMMANDS_URL, SKY_GATEWAY_ID and 32+ character SKY_GATEWAY_HMAC_SECRET.")
    if not os.path.isfile(PEER_TOOL):
        raise RuntimeError("SKY VPN peer manager is not installed.")
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a+") as lock:
        os.chmod(LOCK, 0o600)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        commands = request({"action": "poll"}).get("commands", [])
        if not isinstance(commands, list):
            raise RuntimeError("Invalid command list from server.")
        done = 0
        for command in commands:
            command_id = command.get("id")
            device_id = command.get("device_id")
            if not isinstance(command_id, str) or not isinstance(device_id, str):
                raise RuntimeError("Malformed revoke command; stopping safely.")
            try:
                result = subprocess.run([PEER_TOOL, "revoke", "--device-id", device_id],
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or "Peer revoke failed.")
                peer_result = json.loads(result.stdout)
                if peer_result.get("ok") is not True or peer_result.get("revoked") is not True:
                    raise RuntimeError("Peer manager did not confirm revocation.")
                request({"action": "complete", "command_id": command_id})
                done += 1
                print(json.dumps({"command_id": command_id, "revoked": True}), flush=True)
            except Exception as error:
                try:
                    request({"action": "retry", "command_id": command_id})
                except Exception:
                    pass
                raise RuntimeError("Command " + command_id + " failed; it was returned to pending when possible: " + str(error))
        print(json.dumps({"ok": True, "processed": done}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        sys.exit(1)

"""Turns the Samsung TV off from the Mac over the TV's local remote-control WebSocket.

    python tv_power.py status   power state from the TV's REST API (on / standby / off)
    python tv_power.py pair     connects once; the TV asks "Allow?" and the token is saved
    python tv_power.py off      sends the power key, but only if the TV is on

The TV app itself cannot do this on Tizen 5.5, so the watcher on the Mac does it.
The token is kept in tv-token.txt next to this file (git-ignored).
"""
import os
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
TOKEN_FILE = HERE / "tv-token.txt"


def tv_host():
    host = os.environ.get("TV_HOST", "")
    if not host:
        env = HERE / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.startswith("TV_URL="):
                    host = line.split("=", 1)[1].strip().strip('"').split("//")[-1].split(":")[0]
    return host


def power_state(host):
    """'on', 'standby' or 'off' (not reachable)."""
    try:
        info = requests.get(f"http://{host}:8001/api/v2/", timeout=3).json()
        return info.get("device", {}).get("PowerState", "on")
    except (requests.RequestException, ValueError):
        return "off"


def remote(host, timeout=60):
    from samsungtvws import SamsungTVWS
    return SamsungTVWS(host=host, port=8002, token_file=str(TOKEN_FILE), timeout=timeout, name="ScreenCoach")


def pair(host):
    tv = remote(host)
    tv.open()  # the TV shows the allow prompt on first connection
    tv.close()
    return TOKEN_FILE.exists() and TOKEN_FILE.read_text().strip() != ""


def turn_off(host):
    if power_state(host) != "on":
        return False  # KEY_POWER toggles, so never send it to a TV that is not on
    tv = remote(host, timeout=10)
    tv.send_key("KEY_POWER")
    tv.close()
    for _ in range(10):
        time.sleep(1)
        if power_state(host) != "on":
            return True
    return False


def main():
    host = tv_host()
    if not host:
        sys.exit("TV_URL is missing in vision/.env")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        print(power_state(host))
    elif cmd == "pair":
        print("paired" if pair(host) else "no token (prompt declined or timed out)")
    elif cmd == "off":
        print("off" if turn_off(host) else "not turned off")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()

"""The hub box itself: version and software updates, as seen from the host page.

The update runs as its own system service (root), not inside the hub: the hub only drops a request file in the
status folder (GSB_RUN_DIR, set by gsb-hub.service on the box) and shows the updater's status file. On a PC test
run there is no GSB_RUN_DIR, so updates are simply "not available here".
"""
from __future__ import annotations

import json
import os
import time

from . import VERSION

BUSY = ("requested", "checking", "downloading", "verifying", "installing", "restarting", "flashing")


def run_dir() -> str | None:
    d = os.environ.get("GSB_RUN_DIR")
    return d if d and os.path.isdir(d) else None


def update_status() -> dict | None:
    d = run_dir()
    if not d:
        return None
    try:
        with open(os.path.join(d, "update.json"), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else None
    except (OSError, ValueError):
        pass
    if os.path.exists(os.path.join(d, "update-request")):
        return {"state": "requested", "msg": "Update asked for"}
    return None


POWER = ("poweroff", "reboot")


def power_status() -> str | None:
    """"poweroff" / "reboot" while a switch-off or restart has been asked for (the box goes down right after)."""
    d = run_dir()
    if not d:
        return None
    try:
        with open(os.path.join(d, "power-request"), encoding="ascii") as f:
            a = f.read(16).strip()
        return a if a in POWER else None
    except (OSError, ValueError):
        return None


def info() -> dict:
    st = update_status()
    return {"version": VERSION, "label": os.environ.get("GSB_VERSION_LABEL") or VERSION,
            "on_box": run_dir() is not None, "update": st,
            "busy": bool(st and st.get("state") in BUSY), "power": power_status()}


def request_power(action: str) -> dict:
    """Switch the box off or restart it. Like the update, the hub only drops a request file (one word) in the status
    folder; gsb-power-request.path starts gsb-power.service (root), which reads the word and runs systemctl. The hub
    user never gets sudo. On a PC there is no status folder, so nothing happens."""
    if action not in POWER:
        raise RuntimeError("unknown action")
    d = run_dir()
    if not d:
        raise RuntimeError("Switching off only works on the hub itself.")
    st = update_status()
    if st and st.get("state") in BUSY and time.time() - float(st.get("time") or time.time()) < 1800:
        raise RuntimeError("An update is running. Wait until it's done.")
    tmp = os.path.join(d, ".power-request.tmp")
    with open(tmp, "w", encoding="ascii") as f:
        f.write(action + "\n")
    os.replace(tmp, os.path.join(d, "power-request"))
    return info()


def request_update() -> dict:
    d = run_dir()
    if not d:
        raise RuntimeError("Updates only work on the hub itself.")
    st = update_status()
    if st and st.get("state") in BUSY and time.time() - float(st.get("time") or time.time()) < 1800:
        raise RuntimeError("an update is already running")
    tmp = os.path.join(d, ".update-request.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"source": "online", "time": int(time.time())}, f)
    os.replace(tmp, os.path.join(d, "update-request"))
    try:            # old result off the screen; the updater writes the new status
        os.remove(os.path.join(d, "update.json"))
    except OSError:
        pass
    return info()

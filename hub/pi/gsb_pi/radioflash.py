"""Flash the hub radio (ESP32 on USB) with esptool, as in PROTOCOL.md part C1.

A release may bring firmware/manifest.json {"version", "proto", "sha256", "chip": "esp32", "file"} and the merged
image hub-radio-<version>.bin. After a software update: if the radio runs another version, the game's serial port
is freed (the hub is stopped), the image is written at 0x0, the hub starts again and must see a hello with the new
version. If writing fails, the previous release's image is written back (the ESP32's ROM loader can't be broken).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import time
import urllib.request

from . import launcher, paths
from .util import Runner, read_json, set_status


class FlashError(Exception):
    pass


def manifest(release: str | None) -> tuple[dict, str] | None:
    if not release:
        return None
    m = read_json(os.path.join(release, "firmware", "manifest.json"))
    if not m or m.get("chip") != "esp32" or not m.get("version") or not m.get("sha256"):
        return None
    image = os.path.join(release, "firmware", m.get("file") or f"hub-radio-{m['version']}.bin")
    return (m, image) if os.path.isfile(image) else None


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def find_port() -> str | None:
    ports = sorted(glob.glob("/dev/serial/by-id/*CP210*") + glob.glob("/dev/serial/by-id/*Silicon_Labs*"))
    return ports[0] if ports else None


def esptool() -> str:
    return shutil.which("esptool") or shutil.which("esptool.py") or "esptool"


def flash_command(port: str, image: str) -> list[str]:
    return [esptool(), "--chip", "esp32", "--port", port, "--baud", "460800",
            "--before", "default_reset", "--after", "hard_reset", "write_flash", "0x0", image]


def radio_fw(timeout: float = 2.0) -> str | None:
    try:
        with urllib.request.urlopen(paths.hub_url() + "/api/state?role=host", timeout=timeout) as r:
            s = json.load(r)
        return (s.get("radio") or {}).get("fw") if (s.get("radio") or {}).get("connected") else None
    except (OSError, ValueError):
        return None


def flash(image: str, want_sha: str, port: str, runner: Runner) -> None:
    if sha256(image) != want_sha.lower():
        raise FlashError("This update file is damaged or not from Gettic's Game Show. Get a fresh one.")
    runner.run(flash_command(port, image), timeout=300)


def after_update(release: str, runner: Runner, get_fw=radio_fw, port: str | None = None,
                 wait_s: float = 60, sleep=time.sleep) -> dict:
    found = manifest(release)
    if not found:
        return {"result": "no_firmware"}
    m, image = found
    end = time.monotonic() + wait_s
    now = get_fw()
    while now is None and time.monotonic() < end:     # hub just restarted: wait for the radio's hello
        sleep(1.0)
        now = get_fw()
    if now == m["version"]:
        return {"result": "up_to_date", "version": now}
    port = port or find_port()
    if not port:
        return {"result": "no_radio"}
    set_status("flashing", f"Updating the hub radio to {m['version']}", version=m["version"])
    runner.run(["systemctl", "stop", "gsb-hub"])
    error = None
    try:
        flash(image, m["sha256"], port, runner)
    except (FlashError, RuntimeError) as e:
        error = str(e)
        old = manifest(launcher.release_dir(launcher.load_state()["previous"]))
        if old:
            try:
                flash(old[1], old[0]["sha256"], port, runner)
            except (FlashError, RuntimeError):
                pass
    finally:
        runner.run(["systemctl", "start", "gsb-hub"])
    if error:
        set_status("failed", f"Hub radio update failed: {error}")
        return {"result": "failed", "error": error}
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        if get_fw() == m["version"]:
            set_status("done", f"Hub radio updated to {m['version']}", version=m["version"])
            return {"result": "flashed", "version": m["version"]}
        sleep(1.0)
    set_status("failed", "The hub radio didn't come back with the new version")
    return {"result": "failed", "error": "no hello with the new version"}

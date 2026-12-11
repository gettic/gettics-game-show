"""Starts the hub program from the right version, and goes back to the previous version if a new one fails.

  python3 -m gsb_pi.launcher -- <hub options>        (run by gsb-hub.service, from the factory copy)

Which version: app/state.json {"current", "previous", "pending", "tries"} on the data part.
- After an update "pending" is true. The new version must answer /api/health within HEALTH_S seconds; then it
  counts as good (pending false).
- If it crashes or never answers, systemd restarts this launcher; after MAX_TRIES failed starts it switches back
  to the previous version (and notes the failed one). If neither works, the factory version from the image runs.
The launcher itself always runs from the read-only factory copy, so a bad update can't break the way back.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.request

from . import paths
from .util import read_json, write_json

MAX_TRIES = 2
HEALTH_S = 90


def valid_release(folder: str | None) -> bool:
    return bool(folder) and all(os.path.exists(os.path.join(folder, x))
                                for x in ("VERSION", os.path.join("gsb_hub", "__init__.py"), "web"))


def release_dir(version: str | None) -> str | None:
    return os.path.join(paths.releases(), version) if version else None


def load_state() -> dict:
    s = read_json(paths.state_file(), {}) or {}
    return {"current": s.get("current"), "previous": s.get("previous"), "pending": bool(s.get("pending")),
            "tries": int(s.get("tries") or 0), "failed": s.get("failed"), "last_error": s.get("last_error")}


def choose(state: dict) -> tuple[str, str, dict]:
    """Pick what to start. Returns (folder, label, new state). Pure apart from checking folders exist."""
    s = dict(state)
    if s["pending"] and s["tries"] >= MAX_TRIES:
        s.update(failed=s["current"], current=s["previous"], previous=None, pending=False, tries=0,
                 last_error=f"version {s['current']} did not start; went back to {s['previous'] or 'factory'}")
    if valid_release(release_dir(s["current"])):
        if s["pending"]:
            s["tries"] += 1
        return release_dir(s["current"]), s["current"], s
    if s["pending"]:                        # the new folder is broken: don't wait for MAX_TRIES
        s.update(failed=s["current"], current=s["previous"], previous=None, pending=False, tries=0,
                 last_error=f"version {s['current']} is incomplete; went back")
    if valid_release(release_dir(s["current"])):
        return release_dir(s["current"]), s["current"], s
    return paths.factory(), "factory", s


def healthy(timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(paths.hub_url() + "/api/health", timeout=timeout) as r:
            return r.status == 200
    except OSError:
        return False


def run(hub_args: list[str], health=healthy, popen=subprocess.Popen, health_s: float = HEALTH_S,
        sleep=time.sleep) -> int:
    state = load_state()
    folder, label, new = choose(state)
    if new != state:
        write_json(paths.state_file(), new)
    env = dict(os.environ, PYTHONPATH=folder, GSB_VERSION_LABEL=label)
    print(f"starting hub {label} from {folder}", flush=True)
    child = popen([sys.executable, "-m", "gsb_hub"] + hub_args, cwd=folder, env=env)

    def stop(signum, frame):
        try:
            child.terminate()
        except OSError:
            pass
    try:
        signal.signal(signal.SIGTERM, stop)
    except ValueError:               # not the main thread (tests)
        pass
    end = time.monotonic() + health_s
    ok = False
    while time.monotonic() < end and child.poll() is None:
        if health():
            ok = True
            break
        sleep(1.0)
    if ok and new.get("pending"):
        new.update(pending=False, tries=0)
        write_json(paths.state_file(), new)
        print(f"version {label} confirmed", flush=True)
    if not ok and child.poll() is None:
        print("hub did not answer in time; restarting", flush=True)
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
        return 1
    code = child.wait()
    return code if code else (0 if ok else 1)


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    return run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

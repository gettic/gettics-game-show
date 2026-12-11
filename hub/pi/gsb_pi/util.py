"""Small shared helpers: atomic JSON files, the update status file, running commands (replaceable in tests)."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import tempfile
import time

# no look-alike characters (0/O, 1/l/I), so a password read off the 2" screen is typed right the first time
SAFE = "abcdefghjkmnpqrstuvwxyz23456789"


def random_text(n: int, alphabet: str = SAFE) -> str:
    return "".join(secrets.choice(alphabet) for _ in range(n))


def read_json(path: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path: str, data, mode: int = 0o644) -> None:
    """Write via a temp file + rename (a power cut leaves the old or the new file, never half of one).
    0644 by default: the updater (root) writes files the hub and the 2" screen (user gsb) must read."""
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Runner:
    """Runs system commands. Tests use FakeRunner (records the commands, runs nothing)."""

    def run(self, args: list[str], timeout: float = 120, check: bool = True) -> subprocess.CompletedProcess:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError(f"{args[0]} failed ({r.returncode}): {(r.stderr or r.stdout).strip()[-300:]}")
        return r


def set_status(state: str, msg: str = "", **extra) -> None:
    """What the updater is doing, for the 2" screen and the host page (/run/gsb/update.json)."""
    from . import paths
    write_json(paths.update_status(), dict(extra, state=state, msg=msg, time=int(time.time())))

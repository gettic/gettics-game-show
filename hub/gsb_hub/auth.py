"""Host password and login sessions.

The password is never in the code or the repo. On first start the hub makes a random one and keeps it in
DATA/config/host.json on the device (the 2" screen on the box shows it, so the box must be able to read it).
It can be changed with `python -m gsb_hub --data DIR --set-password`.
"""
from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
import time

from .quiz import atomic_write_json

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"     # no 0/o, 1/l/i: easy to read off a small screen
SESSION_S = 12 * 3600
MAX_FAILS = 5
BLOCK_S = 30


def make_password() -> str:
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))


class HostAuth:
    def __init__(self, config_dir: str, clock=time.monotonic):
        self.path = os.path.join(config_dir, "host.json")
        self.clock = clock
        self.lock = threading.Lock()
        self.sessions: dict[str, float] = {}
        self.fails: dict[str, list] = {}
        self.password = self._load_or_create()

    def _load_or_create(self) -> str:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                pw = json.load(f).get("password")
            if isinstance(pw, str) and len(pw) >= 4:
                return pw
        except (OSError, ValueError):
            pass
        pw = make_password()
        atomic_write_json(self.path, {"password": pw})
        return pw

    def set_password(self, pw: str) -> None:
        if not isinstance(pw, str) or len(pw) < 6:
            raise ValueError("password must be at least 6 characters")
        with self.lock:
            atomic_write_json(self.path, {"password": pw})
            self.password = pw
            self.sessions.clear()

    def login(self, pw, client: str) -> str | None:
        """Returns a session token, or None. Too many wrong tries from one address -> blocked for a while."""
        now = self.clock()
        with self.lock:
            f = self.fails.get(client)
            if f and f[0] >= MAX_FAILS and now - f[1] < BLOCK_S:
                return None
            if isinstance(pw, str) and hmac.compare_digest(pw.encode("utf-8"), self.password.encode("utf-8")):
                self.fails.pop(client, None)
                token = secrets.token_urlsafe(24)
                self.sessions[token] = now + SESSION_S
                return token
            if not f or now - f[1] >= BLOCK_S:
                f = [0, now]
            f[0] += 1
            f[1] = now
            self.fails[client] = f
            return None

    def blocked(self, client: str) -> bool:
        f = self.fails.get(client)
        return bool(f and f[0] >= MAX_FAILS and self.clock() - f[1] < BLOCK_S)

    def valid(self, token) -> bool:
        if not token:
            return False
        with self.lock:
            exp = self.sessions.get(token)
            if exp is None:
                return False
            if exp < self.clock():
                del self.sessions[token]
                return False
            return True

    def logout(self, token) -> None:
        with self.lock:
            self.sessions.pop(token, None)

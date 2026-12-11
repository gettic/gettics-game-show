"""Start the hub:  python -m gsb_hub --data DIR [--radio auto|serial:PATH|tcp:HOST:PORT|none] [--port 8080]

PC test run with the fake radio (two terminals):
  python tools/fake_radio.py --port 7777 --buzzers 4
  python -m gsb_hub --data <a TEST folder> --radio tcp:127.0.0.1:7777 --dev
"""
from __future__ import annotations

import argparse
import getpass
import os
import signal
import sys
import threading

from . import VERSION
from .auth import HostAuth
from .hub import Hub
from .web import serve


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="gsb_hub", description="Gettic's Game Show hub server " + VERSION)
    ap.add_argument("--data", required=True, help="data folder (quizzes, config, saves)")
    ap.add_argument("--radio", default="auto", help="auto | serial:/dev/ttyUSB0 | tcp:127.0.0.1:7777 | none")
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--quiz", help="load this quiz id at start")
    ap.add_argument("--resume", action="store_true", help="continue the saved game at start")
    ap.add_argument("--web", help="web folder (default: the one next to the package)")
    ap.add_argument("--dev", action="store_true", help="dev mode: allows the sim_press command")
    ap.add_argument("--host-url", default="", help="address of the host page shown in the lobby, "
                    "e.g. http://gameshow.local/host")
    ap.add_argument("--no-trust-loopback", action="store_true", help="local requests need a login too")
    ap.add_argument("--set-password", action="store_true", help="set the host password and exit")
    a = ap.parse_args(argv)

    def log(msg):
        print(msg, file=sys.stderr, flush=True)

    os.makedirs(a.data, exist_ok=True)
    auth = HostAuth(os.path.join(a.data, "config"))
    if a.set_password:
        pw = getpass.getpass("New host password: ")
        if pw != getpass.getpass("Again: "):
            log("The two passwords differ; nothing changed.")
            return 1
        try:
            auth.set_password(pw)
        except ValueError as e:
            log(str(e))
            return 1
        log("Host password changed.")
        return 0

    hub = Hub(a.data, a.radio, web_dir=a.web, dev=a.dev, log=log, host_url=a.host_url)
    hub.start()
    if a.resume:
        try:
            hub.command("resume_game")
        except Exception as e:  # noqa: BLE001
            log(f"resume failed: {e}")
    elif a.quiz:
        try:
            hub.command("load_quiz", {"quiz_id": a.quiz})
        except Exception as e:  # noqa: BLE001
            log(f"loading quiz '{a.quiz}' failed: {e}")
    srv = serve(hub, auth, a.bind, a.port, trust_loopback=not a.no_trust_loopback)
    log(f"Hub {VERSION} on http://{a.bind}:{srv.server_address[1]}  radio={a.radio}")
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
    while not stop.wait(0.5):
        pass
    srv.shutdown()
    hub.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

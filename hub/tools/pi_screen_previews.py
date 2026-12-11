"""Previews of the hub's 2" screen (320x240) as PNG pictures, on a PC without Pillow or hardware.

  python tools/pi_screen_previews.py --out <folder>

Draws the same layout steps the Pi draws (gsb_pi.screen.layout) as SVG with the app's own fonts, then has a
headless browser (Edge/Chrome, hidden, muted) turn each into a PNG at 2x size. Test data only (fake passwords).
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys
import tempfile

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "pi"))
sys.path.insert(0, os.path.join(HUB, "tools"))

from gsb_pi.screen import layout, render  # noqa: E402
from show_screens import Shooter, find_browser  # noqa: E402

INFO = {"ssid": "GameShow-K7QX", "wifi_password": "ab3d-ef4h-jk5m", "host_password": "test-pass-not-real",
        "host_url": "http://192.168.4.1", "lan_ip": "192.168.1.57"}
COLORS = ["#ff3b30", "#2f7bff", "#ffcc00", "#34c759", "#af52de", "#ff9500", "#00c7be", "#ff2d55"]
NAMES = ["Anna", "Bo", "Christoffer Mikkelsen", "Dorthe", "Emil", "Frida", "Gustav", "Hanne"]


def state(n=6, phase="question", radio=True, lost=(3,), low=(2,)):
    players = [{"id": i, "name": NAMES[i - 1], "color": COLORS[i - 1], "slot": i} for i in range(1, n + 1)]
    buzzers = [{"id": i, "connected": i not in lost, "battery": 12 if i in low else 95 - i * 7,
                "rssi": -50 - i * 5} for i in range(1, n + 1)]
    return {"phase": phase, "quiz": {"title": "Test quiz"}, "radio": {"connected": radio},
            "players": players, "buzzers": buzzers}


FRAMES = [
    ("01-connect", dict(state=state(phase="lobby"), now=0)),
    ("02-buzzers-6", dict(state=state(), now=0)),
    ("03-buzzers-10", dict(state=state(8, lost=(), low=(5,)), now=0)),
    ("04-no-radio", dict(state=state(radio=False), now=0)),
    ("05-no-buzzers", dict(state={"phase": "question", "quiz": {"title": "Q"}, "radio": {"connected": True},
                                  "players": [], "buzzers": []}, now=0)),
    ("06-update", dict(state=state(phase="lobby"), now=1,
                       upd={"state": "downloading", "msg": "Downloading version 0.2.0 from GitHub", "time": 0,
                            "pct": 40})),
    ("07-update-failed", dict(state=state(phase="lobby"), now=1,
                              upd={"state": "failed", "msg": "Version 0.2.0 did not start; went back to 0.1.0",
                                   "time": 0})),
    ("08-starting", dict(state=None, now=20, down_since=5)),
    ("09-hub-down", dict(state=None, now=300, down_since=5)),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    browser = find_browser()
    if not browser:
        print("no headless browser found")
        return 1
    os.makedirs(a.out, exist_ok=True)
    font_dir = os.path.join(HUB, "web", "themes", "primetime", "fonts", "barlow")
    work = tempfile.mkdtemp(prefix="gsb_pi_previews_")
    try:
        shooter = Shooter(browser, 0, a.out, os.path.join(work, "profile"))
        for name, f in FRAMES:
            ops = layout.build(f["state"], INFO, f.get("upd"), now=f["now"], down_since=f.get("down_since"))
            svg = render.to_svg(ops, font_dir=font_dir, scale=2)
            page = os.path.join(work, name + ".html")
            with open(page, "w", encoding="utf-8") as fh:
                fh.write(f"<!doctype html><html><body style='margin:0;background:#000'>{svg}</body></html>")
            shooter.shot(name, pathlib.Path(page).as_uri(), size="640,480", budget=1500)
        bad = [n for n, ok in shooter.taken if not ok]
        print(f"{len(shooter.taken) - len(bad)}/{len(shooter.taken)} ok")
        return 1 if bad else 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

"""The 2" screen program (gsb-screen.service).

  python3 -m gsb_pi.screen.main              draw on the ST7789 (on the Pi)
  python3 -m gsb_pi.screen.main --png F      draw one frame to a PNG (needs Pillow) and stop

Once a second: the hub's state (http://127.0.0.1/api/state?role=host; the box itself is trusted), the Wi-Fi name
and password (config/hotspot.json), the host password (config/host.json), the update status (/run/gsb/update.json)
and the LAN address. A new frame is only sent when something changed.
Optional config/screen.json: {"rotation": 90 | 270} if the screen is mounted the other way round.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

from .. import paths
from ..util import read_json
from . import layout
from .render import PilRenderer, rgb565


def box_info() -> dict:
    hs = read_json(os.path.join(paths.config(), "hotspot.json"), {}) or {}
    host = read_json(os.path.join(paths.config(), "host.json"), {}) or {}
    return {"ssid": hs.get("ssid"), "wifi_password": hs.get("password"), "host_password": host.get("password"),
            "host_url": "http://192.168.4.1", "lan_ip": lan_ip()}


def lan_ip() -> str | None:
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "dev", "eth0"], capture_output=True, text=True,
                             timeout=2).stdout
        for part in out.split():
            if "/" in part and part[0].isdigit():
                return part.split("/")[0]
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def hub_state() -> dict | None:
    try:
        with urllib.request.urlopen(paths.hub_url() + "/api/state?role=host", timeout=1.5) as r:
            return json.load(r)
    except (OSError, ValueError, socket.timeout):
        return None


def app_dir() -> str:
    """The running version's folder (for the fonts)."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(os.path.dirname(os.path.dirname(here)))      # <app>/pi/gsb_pi/screen -> <app>


def frame_for(renderer, state, info, upd, now, down_since):
    ops = layout.build(state, info, upd, now, down_since, measure=lambda t, s: renderer.measure(t, s))
    return renderer.draw(ops)


def main(argv: list[str]) -> int:
    renderer = PilRenderer(app_dir())
    if argv[:1] == ["--png"] and len(argv) == 2:
        img = frame_for(renderer, hub_state(), box_info(), read_json(paths.update_status()), time.time(), None)
        img.save(argv[1])
        return 0
    from .st7789 import ST7789, LgpioPins, open_spi
    cfg = read_json(os.path.join(paths.config(), "screen.json"), {}) or {}
    lcd = ST7789(open_spi(), LgpioPins(), rotation=int(cfg.get("rotation", 90)))
    lcd.init()
    last, down_since, info, info_at = None, time.time(), {}, 0.0
    while True:
        now = time.time()
        if now - info_at > 10:                         # passwords and LAN address change rarely
            info, info_at = box_info(), now
        state = hub_state()
        if state is not None:
            down_since = None
        elif down_since is None:
            down_since = now
        img = frame_for(renderer, state, info, read_json(paths.update_status()), now, down_since or now)
        data = img.tobytes()
        if data != last:
            lcd.show(rgb565(img.getdata(), img.width, img.height))
            last = data
        time.sleep(1.0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

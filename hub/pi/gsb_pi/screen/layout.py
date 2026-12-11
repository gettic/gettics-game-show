"""What the 2" screen shows. Pure functions: hub state + box info in, a list of drawing steps out.

Drawing steps (320x240, black background):
  ("rect", x, y, w, h, color)
  ("text", x, y, text, size, color, bold)      x, y = top-left of the text box
Colors match the host side (black and red); green / amber / red keep their meaning (ok / warning / problem).
"""
from __future__ import annotations

W, H = 320, 240
BG, RED, WHITE, MUTED, OK, WARN, BAD, CARD = "#000000", "#e3132b", "#ffffff", "#c4c4c4", "#4be38a", "#ffb020", "#ff5a6a", "#161616"
BUSY_STATES = ("checking", "downloading", "verifying", "installing", "restarting", "flashing")
PAGE_S = 8


def approx_width(text: str, size: int) -> float:
    """Text width without a font engine (previews on a PC). The Pi measures with the real font."""
    w = 0.0
    for ch in text:
        if ch in "il.,:;'|!I":
            w += 0.26
        elif ch in "mwMW@":
            w += 0.82
        elif ch.isupper() or ch in "#%&":
            w += 0.6
        elif ch.isdigit():
            w += 0.53
        elif ch == " ":
            w += 0.24
        else:
            w += 0.5
    return w * size


class Painter:
    def __init__(self, measure=approx_width):
        self.ops: list[tuple] = []
        self.measure = measure

    def rect(self, x, y, w, h, color):
        self.ops.append(("rect", int(x), int(y), int(w), int(h), color))

    def text(self, x, y, text, size, color=WHITE, bold=True, maxw=None):
        text = str(text)
        if maxw is not None and self.measure(text, size) > maxw:
            while text and self.measure(text + "…", size) > maxw:
                text = text[:-1]
            text = text.rstrip() + "…"
        self.ops.append(("text", int(x), int(y), text, int(size), color, bool(bold)))
        return self.measure(text, size)


def header(p: Painter, title: str, right: str = "", right_color: str = MUTED):
    p.rect(0, 0, W, 34, BG)
    p.text(10, 5, title, 20, WHITE)
    p.rect(0, 33, W, 3, RED)
    if right:
        p.text(W - 10 - p.measure(right, 14), 10, right, 14, right_color, bold=False)


def radio_line(state: dict | None) -> tuple[str, str]:
    if not state:
        return "Hub starting", WARN
    r = state.get("radio") or {}
    if not r.get("connected"):
        return "No radio", BAD
    bs = state.get("buzzers") or []
    lost = sum(1 for b in bs if not b.get("connected"))
    return f"Radio OK · {len(bs) - lost}/{len(bs)} buzzers", WARN if lost else OK


def page_connect(p: Painter, info: dict, state: dict | None):
    header(p, "GAME SHOW", *radio_line(state))
    rows = [("Wi-Fi name", info.get("ssid") or "-", WHITE),
            ("Wi-Fi password", info.get("wifi_password") or "-", WHITE),
            ("Host page", info.get("host_url") or "http://192.168.4.1", WHITE),
            ("Host password", info.get("host_password") or "-", WHITE)]
    y = 40
    for label, value, color in rows:
        p.text(12, y, label, 13, MUTED, bold=False)
        p.text(12, y + 15, value, 22, color, maxw=W - 24)
        y += 44
    if info.get("lan_ip"):
        p.text(12, H - 18, f"LAN cable: http://{info['lan_ip']}", 13, MUTED, bold=False, maxw=W - 24)


def battery_icon(p: Painter, x, y, pct):
    color = BAD if pct is not None and pct < 20 else WARN if pct is not None and pct < 40 else OK
    p.rect(x, y, 22, 12, MUTED)
    p.rect(x + 1, y + 1, 20, 10, BG)
    p.rect(x + 22, y + 3, 2, 6, MUTED)
    if pct is not None:
        p.rect(x + 2, y + 2, max(1, round(18 * max(0, min(100, pct)) / 100)), 8, color)
    return color


def signal_icon(p: Painter, x, y, rssi, connected):
    n = 0 if not connected or rssi is None else 3 if rssi > -60 else 2 if rssi > -75 else 1
    for i in range(3):
        h = 4 + i * 4
        p.rect(x + i * 6, y + 12 - h, 4, h, OK if i < n else "#444444")


def page_buzzers(p: Painter, state: dict):
    line, color = radio_line(state)
    header(p, "BUZZERS", line, color)
    players = {pl["id"]: pl for pl in state.get("players") or []}
    bs = sorted(state.get("buzzers") or [], key=lambda b: (players.get(b["id"], {}).get("slot", 99), b["id"]))
    if not bs:
        p.text(12, 70, "No buzzers paired yet.", 18, WHITE)
        p.text(12, 100, "Open pairing on the host page,", 14, MUTED, bold=False)
        p.text(12, 120, "then press each buzzer's dome.", 14, MUTED, bold=False)
        return
    radio_ok = bool((state.get("radio") or {}).get("connected"))
    per_col, top = (5, 42) if radio_ok else (4, 72)
    if not radio_ok:                     # the buzzer values below are old: say so plainly
        p.rect(0, 38, W, 30, BAD)
        p.text(10, 42, "RADIO LOST: buzzers can't answer", 16, BG)
    shown = bs[:per_col * 2]
    cw, ch = 154, 38
    for i, b in enumerate(shown):
        col, row = i // per_col, i % per_col
        x, y = 4 + col * (cw + 4), top + row * (ch + 2)
        pl = players.get(b["id"])
        p.rect(x, y, cw, ch, CARD)
        p.rect(x, y, 6, ch, pl["color"] if pl else "#666666")
        name = pl["name"] if pl else f"Buzzer {b['id']}"
        p.text(x + 11, y + 2, name, 16, WHITE, maxw=cw - 16)
        if not radio_ok:
            p.text(x + 11, y + 20, "unknown", 13, MUTED, bold=False)
        elif not b.get("connected"):
            p.rect(x + 11, y + 21, 72, 14, WARN)
            p.text(x + 14, y + 21, "NO SIGNAL", 11, BG)
        else:
            pct = b.get("battery")
            c = battery_icon(p, x + 11, y + 22, pct)
            p.text(x + 40, y + 20, f"{pct}%" if pct is not None else "?", 13, c if c != OK else WHITE, bold=False)
            signal_icon(p, x + cw - 24, y + 22, b.get("rssi"), True)
    if len(bs) > len(shown):
        p.text(W - 70, H - 16, f"+{len(bs) - len(shown)} more", 12, MUTED, bold=False)


def page_update(p: Painter, upd: dict):
    failed = upd.get("state") == "failed"
    header(p, "UPDATE", "problem" if failed else "please wait", BAD if failed else WARN)
    p.text(12, 54, "Update failed" if failed else "Updating…", 26, BAD if failed else WHITE)
    words, line, y = str(upd.get("msg") or "").split(), "", 96
    for w in words:                                  # simple word wrap
        test = (line + " " + w).strip()
        if p.measure(test, 16) > W - 24 and line:
            p.text(12, y, line, 16, WHITE, bold=False)
            y, line = y + 22, w
        else:
            line = test
    if line:
        p.text(12, y, line, 16, WHITE, bold=False)
    if upd.get("pct") is not None:
        p.rect(12, 190, W - 24, 14, "#333333")
        p.rect(12, 190, round((W - 24) * max(0, min(100, upd["pct"])) / 100), 14, RED)
    if not failed:
        p.text(12, H - 20, "Don't switch the box off.", 13, WARN, bold=False)


def page_starting(p: Painter, info: dict, seconds: float):
    header(p, "GAME SHOW", "starting" if seconds < 90 else "problem", WARN if seconds < 90 else BAD)
    if seconds < 90:
        p.text(12, 70, "Starting…", 28, WHITE)
        p.text(12, 112, "The show appears on the TV soon.", 15, MUTED, bold=False)
    else:
        p.text(12, 64, "The hub program", 22, BAD)
        p.text(12, 92, "isn't running.", 22, BAD)
        p.text(12, 130, "Switch the box off and on again.", 15, WHITE, bold=False)
        p.text(12, 152, "If that doesn't help: use the spare", 15, MUTED, bold=False)
        p.text(12, 172, "start card or a USB update stick.", 15, MUTED, bold=False)


def choose_page(state: dict | None, upd: dict | None, now: float, down_since: float | None) -> str:
    if upd and (upd.get("state") in BUSY_STATES or (upd.get("state") == "failed" and now - upd.get("time", 0) < 120)):
        return "update"
    if state is None:
        return "starting"
    if state.get("phase") in (None, "lobby") or not state.get("quiz"):
        return "connect" if int(now // PAGE_S) % 2 == 0 else "buzzers"
    return "buzzers"


def build(state: dict | None, info: dict, upd: dict | None = None, now: float = 0.0,
          down_since: float | None = None, measure=approx_width, page: str | None = None) -> list[tuple]:
    p = Painter(measure)
    page = page or choose_page(state, upd, now, down_since)
    if page == "update":
        page_update(p, upd or {})
    elif page == "starting":
        page_starting(p, info, now - (down_since or now))
    elif page == "connect":
        page_connect(p, info, state)
    else:
        page_buzzers(p, state or {})
    return p.ops

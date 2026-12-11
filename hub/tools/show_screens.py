"""Headless screenshots of the show page in every main state, driven by the fake radio.

  python tools/show_screens.py --out <folder>

Starts the real hub server (temporary TEST data folder, demo quiz) with the fake radio, plays a game with
10 fake buzzers, and after each step asks a headless browser (Edge / Chrome / Chromium) for a 1920x1080 PNG
of /show/?once=1&test=1. Nothing appears on screen, no sound plays. The temp data and browser profile are
removed at the end.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsb_hub import quiz as quiz_mod  # noqa: E402
from gsb_hub.auth import HostAuth  # noqa: E402
from gsb_hub.fakeradio import FakeRadio  # noqa: E402
from gsb_hub.hub import Hub  # noqa: E402
from gsb_hub.web import serve  # noqa: E402

NAMES = ["Anna", "Mikkel", "Sofie", "Jonas", "Emma", "Lucas", "Freja", "Oliver", "Ida", "Noah"]
MACS = [f"24:6F:28:00:01:{i:02X}" for i in range(1, 11)]

DEMO_QUIZ = {
    "format": 1, "title": "Friday Night Quiz",
    "settings": {"answer_countdown_s": 10},
    "rounds": [
        {"title": "Round 1", "questions": [
            {"id": "q1", "type": "buzz", "text": "Which planet in our solar system has the most moons?",
             "answer": "Saturn", "notes": "Also accept: the ringed planet"},
            {"id": "q2", "type": "buzz", "text": "Which planet is this?", "picture": "media/planet.svg",
             "answer": "Jupiter"},
        ]},
        {"title": "Round 2", "questions": [
            {"id": "q3", "type": "choice", "text": "Which of these animals can sleep standing up?",
             "options": ["Horse", "Cat", "Rabbit", "Dolphin"], "correct": "A"},
            {"id": "q4", "type": "truefalse", "text": "A group of flamingos is called a flamboyance.",
             "correct": True},
        ]},
    ],
}

PLANET_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">
<defs><radialGradient id="g" cx="40%" cy="35%" r="70%"><stop offset="0" stop-color="#f3d9b1"/>
<stop offset=".6" stop-color="#c8925a"/><stop offset="1" stop-color="#6b4424"/></radialGradient></defs>
<circle cx="200" cy="150" r="120" fill="url(#g)"/>
<g fill="none" stroke-width="10" opacity=".55"><path d="M84 120 Q200 100 316 120" stroke="#8a5530"/>
<path d="M80 160 Q200 140 320 160" stroke="#a86b3c"/><path d="M92 196 Q200 180 308 196" stroke="#8a5530"/></g>
<ellipse cx="250" cy="185" rx="26" ry="15" fill="#b4553a"/></svg>"""


def find_browser() -> str | None:
    cands = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for c in cands:
        if os.path.isfile(c):
            return c
    for name in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge"):
        p = shutil.which(name)
        if p:
            return p
    return None


# Linux CI (GitHub runner, containers): Chrome's sandbox often can't start there (no user namespaces, or root),
# and /dev/shm is small. These pages are our own local test pages, so running them without the sandbox is fine.
LINUX_FLAGS = ["--no-sandbox", "--disable-dev-shm-usage"] if sys.platform.startswith("linux") else []


class Shooter:
    def __init__(self, browser, port, out, profile):
        self.browser, self.port, self.out, self.profile = browser, port, out, profile
        self.taken = []
        self.last_err = ""

    def url(self, page):
        return page if page.startswith(("http:", "file:")) else f"http://127.0.0.1:{self.port}{page}"

    def dump(self, page, budget=5000) -> str:
        """The page's DOM after scripts ran (headless, nothing on screen)."""
        args = [self.browser, "--headless=new", "--disable-gpu", "--mute-audio", "--no-first-run",
                "--no-default-browser-check", f"--user-data-dir={self.profile}", *LINUX_FLAGS,
                f"--virtual-time-budget={budget}", "--dump-dom", self.url(page)]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        r = subprocess.run(args, capture_output=True, timeout=90, creationflags=flags)
        self.last_err = r.stderr.decode("utf-8", "replace")[-800:]
        return r.stdout.decode("utf-8", "replace")

    def shot(self, name, page="/show/?once=1&test=1", size="1920,1080", scale=1, budget=3000):
        path = os.path.join(self.out, name + ".png")
        if os.path.exists(path):
            os.remove(path)
        args = [self.browser, "--headless=new", "--disable-gpu", "--mute-audio", "--no-first-run",
                "--hide-scrollbars", "--no-default-browser-check", f"--user-data-dir={self.profile}", *LINUX_FLAGS,
                f"--window-size={size}", f"--force-device-scale-factor={scale}",
                f"--virtual-time-budget={budget}", f"--screenshot={path}", self.url(page)]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, creationflags=flags)
        ok = os.path.isfile(path) and os.path.getsize(path) > 10000
        self.taken.append((name, ok))
        print(f"{'ok  ' if ok else 'FAIL'} {name}", flush=True)


def wait(hub, pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        s = hub.snapshot("host")
        if pred(s):
            return s
        time.sleep(0.02)
    raise RuntimeError("state never reached; last phase " + str(hub.snapshot("host").get("phase")))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--browser")
    a = ap.parse_args()
    browser = a.browser or find_browser()
    if not browser:
        print("No headless browser found (Edge, Chrome or Chromium).")
        return 2
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="gsb_show_screens_")
    data, profile = os.path.join(tmp, "data"), os.path.join(tmp, "profile")
    folder = os.path.join(data, "quizzes", "demo")
    quiz_mod.save(folder, DEMO_QUIZ)
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    with open(os.path.join(folder, "media", "planet.svg"), "w", encoding="utf-8") as f:
        f.write(PLANET_SVG)

    fake = FakeRadio(hb_s=0.3, status_s=0).start()
    radio_port = fake.port
    for m in MACS:
        fake.add_buzzer(m)
    hub = Hub(data, f"tcp:127.0.0.1:{radio_port}", dev=True, host_url="http://gameshow.local/host")
    hub.start()
    srv = serve(hub, HostAuth(os.path.join(data, "config")), "127.0.0.1", 0, trust_loopback=True)
    sh = Shooter(browser, srv.server_address[1], a.out, profile)
    c = hub.command
    try:
        wait(hub, lambda s: s["radio"]["connected"])
        c("load_quiz", {"quiz_id": "demo"})
        for m in MACS:
            fake.request_pair(m)
        fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values()))
        wait(hub, lambda s: s["paired"] == 10)
        for m in MACS[:6]:
            fake.press(m)
        s = wait(hub, lambda s: len(s["players"]) == 6)
        for p, n in zip(s["players"][:4], NAMES):
            c("rename_player", {"player": p["id"], "name": n})
        time.sleep(0.2)
        sh.shot("01_lobby")

        for m in MACS[6:]:
            fake.press(m)
        s = wait(hub, lambda s: len(s["players"]) == 10)
        for p, n in zip(s["players"], NAMES):
            c("rename_player", {"player": p["id"], "name": n})
        c("start")
        wait(hub, lambda s: s["mode"] and s["mode"]["open"])
        fake.drop(MACS[5])
        wait(hub, lambda s: any(not p["connected"] for p in s["players"]))
        sh.shot("02_buzz_question")

        fake.restore(MACS[5])
        wait(hub, lambda s: all(p["connected"] for p in s["players"]))
        fake.press(MACS[1], after_ms=930)
        fake.press(MACS[0], after_ms=810)
        fake.press(MACS[3], after_ms=1120)
        wait(hub, lambda s: s["mode"]["state"] == "buzzed")
        sh.shot("03_buzzed")
        c("judge_right")
        wait(hub, lambda s: s["phase"] == "reveal")
        sh.shot("04_buzz_reveal")

        c("next")
        wait(hub, lambda s: s["question"] and s["question"]["id"] == "q2")
        sh.shot("05_picture_question")
        c("skip")
        c("next")
        s = wait(hub, lambda s: s["phase"] == "scores")
        for p, v in zip(s["players"], [5820, 4730, 3350, 5140, 4210, 2400, 3900, 2980, 1090, 1760]):
            c("set_score", {"player": p["id"], "score": v})
        time.sleep(0.2)
        sh.shot("06_scoreboard")

        # keyboard check: the page itself presses Space (= next) in headless Edge
        sh.shot("_keytest", page="/show/?once=1&test=1&key=%20")
        os.remove(os.path.join(a.out, "_keytest.png"))
        wait(hub, lambda s: s["mode"] and s["mode"]["type"] == "choice" and s["mode"]["open"])
        print("ok   keyboard: Space on the show page moved the show to the next question", flush=True)
        for m, b, ms in zip(MACS[:7], "AABADAC", (1200, 2100, 2600, 3000, 3500, 4100, 4800)):
            fake.press(m, b, after_ms=ms)
        wait(hub, lambda s: s["mode"]["answered_count"] == 7)
        sh.shot("07_choice")
        c("reveal")
        wait(hub, lambda s: s["phase"] == "reveal")
        sh.shot("08_choice_reveal")

        c("next")
        wait(hub, lambda s: s["mode"] and s["mode"]["type"] == "truefalse")
        for m, b in zip(MACS[:4], "ABAA"):
            fake.press(m, b, after_ms=1500)
        wait(hub, lambda s: s["mode"]["answered_count"] == 4)
        sh.shot("09_truefalse")
        c("pause")
        time.sleep(0.2)
        sh.shot("10_paused")
        c("resume")

        fake.stop()                                   # the radio dies mid-question
        wait(hub, lambda s: not s["radio"]["connected"], timeout=8)
        sh.shot("11_radio_lost")
        fake = FakeRadio(port=radio_port, hb_s=0.3, status_s=0).start()   # radio comes back
        for m, p in zip(MACS, hub.snapshot("host")["players"]):
            fake.add_buzzer(m, bid=hub.game.pairs[m])
        wait(hub, lambda s: s["radio"]["connected"], timeout=8)

        c("reveal")
        c("next")
        wait(hub, lambda s: s["phase"] == "scores")
        c("next")
        wait(hub, lambda s: s["phase"] == "finished")
        sh.shot("12_final_scores")
    finally:
        srv.shutdown()
        srv.server_close()
        hub.stop()
        fake.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [n for n, ok in sh.taken if not ok]
    print(f"{len(sh.taken) - len(bad)} of {len(sh.taken)} screenshots in {a.out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

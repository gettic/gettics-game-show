"""Headless phone screenshots of the host page (390x844 at 2x), driven by the fake radio.

  python tools/host_screens.py --out <folder>

Same set-up as show_screens.py (temporary TEST data, demo quiz, 10 fake buzzers, real server). It also checks
that taps on the page reach the server (?click=<selector> taps one button in headless Edge). Nothing appears
on screen, no sound plays; temp data and the browser profile are removed at the end.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gsb_hub import quiz as quiz_mod  # noqa: E402
from gsb_hub.auth import HostAuth  # noqa: E402
from gsb_hub.fakeradio import FakeRadio  # noqa: E402
from gsb_hub.hub import Hub  # noqa: E402
from gsb_hub.web import serve  # noqa: E402
from show_screens import DEMO_QUIZ, MACS, NAMES, PLANET_SVG, Shooter, find_browser, wait  # noqa: E402

PHONE = "390,844"
FAKE_PW = "test-pass-not-real"      # fake, only for this temporary test hub


def q(selector):
    """URL-encode a CSS selector for the ?click= option."""
    return urllib.parse.quote(selector, safe="")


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
    tmp = tempfile.mkdtemp(prefix="gsb_host_screens_")
    data, profile = os.path.join(tmp, "data"), os.path.join(tmp, "profile")
    folder = os.path.join(data, "quizzes", "demo")
    quiz_mod.save(folder, DEMO_QUIZ)
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    with open(os.path.join(folder, "media", "planet.svg"), "w", encoding="utf-8") as f:
        f.write(PLANET_SVG)
    kids = copy.deepcopy(DEMO_QUIZ)
    kids["title"] = "Kids' Birthday Quiz"
    quiz_mod.save(os.path.join(data, "quizzes", "kids"), kids)
    # a game that was running when the power went (so the picker offers "Resume")
    quiz_mod.atomic_write_json(os.path.join(data, "saves", "current.json"), {
        "format": 1, "quiz_id": "demo", "phase": "question", "resume_pos": [0, 1], "played": ["q1"],
        "round_counter": 5, "score_log": [],
        "players": [{"id": 1, "name": "Anna", "color": "#e0454c", "color_name": "red", "slot": 1, "named": True, "score": 1000}]})

    fake = FakeRadio(hb_s=0.3, status_s=0).start()
    radio_port = fake.port
    for m in MACS:
        fake.add_buzzer(m)
    hub = Hub(data, f"tcp:127.0.0.1:{radio_port}", dev=True, host_url="http://gameshow.local/host")
    hub.start()
    auth = HostAuth(os.path.join(data, "config"))
    auth.set_password(FAKE_PW)
    srv = serve(hub, auth, "127.0.0.1", 0, trust_loopback=True)
    sh = Shooter(browser, srv.server_address[1], a.out, profile)
    c = hub.command
    checks = []

    def frame(size):
        w, h = size.split(",")
        return f"/host/?once=1&test=1&vw={w}&vh={h}"

    def shot(name, extra="", size=PHONE):
        sh.shot(name, page=frame(size) + extra, size=size, scale=2)

    def tap(selectors, pred, what):
        if isinstance(selectors, str):
            selectors = [selectors]
        sh.shot("_tap", page=frame(PHONE) + "".join("&click=" + q(x) for x in selectors), size=PHONE)
        os.remove(os.path.join(a.out, "_tap.png"))
        try:
            wait(hub, pred, timeout=4)
            checks.append((what, True))
            print(f"ok   tap: {what}", flush=True)
        except RuntimeError:
            checks.append((what, False))
            print(f"FAIL tap: {what}", flush=True)

    try:
        wait(hub, lambda s: s["radio"]["connected"])
        srv.trust_loopback = False                 # a phone on the Wi-Fi: login needed
        shot("01_login")
        shot("01b_wrong_password", extra="&pw=not-the-password")
        checks.append(("wrong password gives no session", not auth.sessions))
        shot("01c_after_login", extra="&pw=" + q(FAKE_PW))
        checks.append(("right password gives a session", len(auth.sessions) == 1))
        for what, ok in checks:
            print(f"{'ok  ' if ok else 'FAIL'} login: {what}", flush=True)
        srv.trust_loopback = True                  # from here on the headless browser counts as logged in
        shot("02_choose_quiz")
        # the Hub card as on the box: a temp status folder stands in for /run/gsb (nothing switches off: on a PC
        # no service watches the request file; the harness only checks it was written)
        run = os.path.join(tmp, "run")
        os.makedirs(run)
        old_run = os.environ.get("GSB_RUN_DIR")
        os.environ["GSB_RUN_DIR"] = run
        req = os.path.join(run, "power-request")
        try:
            shot("02b_hub_card", size="390,1900")
            tap(['[data-key="poweroff"]', '[data-act="power"][data-action="poweroff"]'],
                lambda s: os.path.exists(req), "Switch off needs two taps and writes the request")
            with open(req) as f:
                checks.append(("power request is the single word poweroff", f.read() == "poweroff\n"))
            shot("02c_switching_off", size="390,1900")
            os.remove(req)
            sh.shot("_tap", page=frame(PHONE) + "&click=" + q('[data-key="reboot"]'), size=PHONE)
            os.remove(os.path.join(a.out, "_tap.png"))
            time.sleep(0.5)
            checks.append(("one tap on Restart does nothing yet", not os.path.exists(req)))
            print(f"{'ok  ' if checks[-1][1] else 'FAIL'} {checks[-1][0]}", flush=True)
        finally:
            if old_run is None:
                os.environ.pop("GSB_RUN_DIR", None)
            else:
                os.environ["GSB_RUN_DIR"] = old_run
        tap('[data-cmd="load_quiz"]', lambda s: s["quiz"] is not None, "LOAD loads the quiz")

        for m in MACS:
            fake.request_pair(m)
        fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values()))
        for m in MACS[:7]:
            fake.press(m)
        s = wait(hub, lambda s: len(s["players"]) == 7)
        for p, n in zip(s["players"][:5], NAMES):
            c("rename_player", {"player": p["id"], "name": n})
        fake.status_all()
        time.sleep(0.2)
        shot("03_lobby")
        shot("04_naming_a_player", extra="&click=" + q(".prow.new [data-act=edit]"))
        shot("05_lobby_full_list", size="390,1700")

        for m in MACS[7:]:
            fake.press(m)
        s = wait(hub, lambda s: len(s["players"]) == 10)
        for p, n in zip(s["players"], NAMES):
            c("rename_player", {"player": p["id"], "name": n})
        tap('.bar [data-cmd="next"]', lambda s: s["phase"] == "question", "START (bottom bar) starts the quiz")
        wait(hub, lambda s: s["mode"]["open"])
        shot("06_buzz_open")

        fake.press(MACS[1], after_ms=930)
        fake.press(MACS[0], after_ms=810)
        fake.press(MACS[3], after_ms=1120)
        wait(hub, lambda s: s["mode"]["state"] == "buzzed")
        shot("07_buzzed_right_wrong")
        fake.press(MACS[4], after_ms=700, before_lock=True)   # pressed before the winner, arrived after the decision
        s = wait(hub, lambda s: any(x.get("late") for x in s["mode"]["queue"]))
        late_ok = s["mode"]["winner"] == s["players"][0]["id"] and s["mode"]["queue"][0]["earlier_ms"] == 110
        checks.append(("late earlier press: winner kept, flagged first in line", late_ok))
        print(f"{'ok  ' if late_ok else 'FAIL'} late press flagged", flush=True)
        shot("07b_late_press_flagged")
        tap('[data-cmd="judge_right"]', lambda s: s["phase"] == "reveal" and s["players"][0]["score"] == 1000,
            "RIGHT gives the points and reveals")
        shot("08_buzz_result")
        shot("08b_changing_points", extra="&click=" + q('.prow[data-act]'))
        tap(['.prow[data-act]', '.pedit [data-d="100"]'], lambda s: s["players"][0]["score"] == 1100,
            "tap player, +100 adds 100 points")

        c("next"); c("skip"); c("next")
        wait(hub, lambda s: s["phase"] == "scores")
        c("next")
        wait(hub, lambda s: s["mode"] and s["mode"]["type"] == "choice")
        for m, b, ms in zip(MACS[:7], "AABADAC", (1200, 2100, 2600, 3000, 3500, 4100, 4800)):
            fake.press(m, b, after_ms=ms)
        wait(hub, lambda s: s["mode"]["answered_count"] == 7)
        shot("09_choice_answers")
        c("reveal")
        wait(hub, lambda s: s["phase"] == "reveal")
        shot("10_choice_results")

        fake.buzzer(MACS[8]).bat_pct = 12
        fake.buzzer(MACS[4]).bat_pct = 34
        fake.status_all()
        fake.drop(MACS[5])
        wait(hub, lambda s: any(not p["connected"] for p in s["players"]))
        fake.more_limit = 1                        # the radio cuts long delivery lists ("+N more")
        fake.buzzer(MACS[6]).connected = False
        fake.buzzer(MACS[7]).connected = False
        hub.radio.send({"cmd": "led", "to": [fake.buzzer(m).bid for m in MACS[5:8]], "leds": [{"i": "dome", "fx": "auto"}]})
        s = wait(hub, lambda s: s.get("not_confirmed_more", 0) > 0)
        more_ok = s["not_confirmed_more"] == 2 and len(s["not_confirmed"]) == 1
        checks.append(("cut delivery list shows +N more", more_ok))
        print(f"{'ok  ' if more_ok else 'FAIL'} not confirmed +N more", flush=True)
        fake.buzzer(MACS[6]).connected = True
        fake.buzzer(MACS[7]).connected = True
        fake.more_limit = 0
        time.sleep(0.2)
        shot("11_buzzers_and_batteries", size="390,1900")
        fake.restore(MACS[5])
        # signal (range) test: the Test button on a buzzer row; the radio reports once a second (fast here)
        fake.range_every_s, fake.range_rssi = 0.25, -72
        tap('#bz .prow [data-cmd="range_test"]', lambda s: s.get("range_test") and s["range_test"]["running"],
            "TEST starts a signal test")
        wait(hub, lambda s: s["range_test"]["reports"] >= 6, timeout=6)
        shot("11b_signal_test", size="390,2300")
        c("range_test", {"buzzer": hub.snapshot("host")["range_test"]["buzzer"], "seconds": 0})

        c("next")
        wait(hub, lambda s: s["mode"] and s["mode"]["type"] == "truefalse")
        tap('.bar [data-cmd="pause"]', lambda s: s["paused"], "PAUSE pauses")
        shot("12_paused")
        c("resume")
        fake.stop()
        wait(hub, lambda s: not s["radio"]["connected"], timeout=8)
        shot("13_radio_lost")
        c("reveal"); c("next"); c("next")
        wait(hub, lambda s: s["phase"] == "finished")
        shot("14_final")
        tap(['.bar [data-key="newgame"]', '.bar [data-key="newgame"]'], lambda s: s["phase"] == "lobby",
            "NEW GAME needs two taps, then goes to the lobby")
    finally:
        srv.shutdown()
        srv.server_close()
        hub.stop()
        fake.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [n for n, ok in sh.taken if not ok and not n.startswith("_")] + [w for w, ok in checks if not ok]
    print(f"{sum(1 for n, ok in sh.taken if ok and not n.startswith('_'))} screenshots, "
          f"{sum(1 for _, ok in checks if ok)}/{len(checks)} tap checks ok -> {a.out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

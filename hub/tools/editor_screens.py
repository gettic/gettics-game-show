"""Headless screenshots + checks of the quiz editor (laptop size 1600x900, one at 1920x1080).

  python tools/editor_screens.py --out <folder>

Uses a temporary TEST data folder (demo quiz with a picture and a short sound), the real server, and headless
Edge/Chrome (nothing on screen, no sound). Checks that edits made on the page reach the quiz files (autosave),
that templates and the spreadsheet template make new quizzes, that delete moves a quiz to the trash, that the
editor also opens from a folder (file://), and that no page had a script error. Also the optional "Make it with
AI" view and the host page's key card, against a FAKE API on 127.0.0.1 with a fake key (the real API is never
called). Temp data is removed at the end.
"""
from __future__ import annotations

import argparse
import copy
import io
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import urllib.parse
import wave

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HUB, os.path.join(HUB, "tools")]

from gsb_hub import aiquiz  # noqa: E402
from gsb_hub import quiz as quiz_mod  # noqa: E402
from gsb_hub.auth import HostAuth  # noqa: E402
from gsb_hub.hub import Hub  # noqa: E402
from gsb_hub.web import serve  # noqa: E402
from show_screens import DEMO_QUIZ, PLANET_SVG, Shooter, find_browser  # noqa: E402

LAPTOP = "1600,900"
BAD_CSV = ("question;type;A;B;correct;points\r\nWhat is 2+2?;buzz;;;;\r\nPick one;choice;Red;Blue;Z;\r\n"
           "Is water wet?;truefalse;;;maybe;\r\nHow far?;buzz;;;;far\r\n")


FAKE_KEY = "sk-ant-FAKE"          # fake: the real API is never called
AI_PASTE = ("Sure! Here is your quiz:\n```csv\n"
            "round,type,question,answer,A,B,C,D,correct,points,time,picture,sound,notes\n"
            "Warm-up,buzz,Which plumber first appeared in Donkey Kong?,Mario,,,,,,,,,,Originally called Jumpman\n"
            "Warm-up,choice,Which console came out first?,,Atari 2600,NES,Mega Drive,,A,,,,,Media idea: photos of the consoles\n"
            "Warm-up,choice,Which company made Sonic?,,Sega,,,,B,,,,,\n"
            "Warm-up,truefalse,Tetris was made in the Soviet Union.,,,,,,maybe,,,,,\n```\nHave fun!")
FAKE_ANSWER = {"title": "Retro video games", "rounds": [{"title": "Warm-up", "questions": [
    {"type": "buzz", "text": "Which plumber first appeared in Donkey Kong?", "answer": "Mario", "options": [],
     "correct": "", "notes": "", "media_idea": ""},
    {"type": "choice", "text": "Which console came out first?", "answer": "", "options": ["Atari 2600", "NES"],
     "correct": "A", "notes": "", "media_idea": "Photos of both consoles"},
    {"type": "truefalse", "text": "Tetris was made in the Soviet Union.", "answer": "", "options": [],
     "correct": "true", "notes": "", "media_idea": ""}]}]}


class FakeAPI:
    """A stand-in for the Anthropic API on 127.0.0.1: always answers FAKE_ANSWER."""

    def __init__(self):
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        self.requests = []
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                api.requests.append({"key": self.headers.get("x-api-key")})
                body = json.dumps({"type": "message", "stop_reason": "end_turn",
                                   "content": [{"type": "text", "text": json.dumps(FAKE_ANSWER)}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1/messages"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def tiny_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(struct.pack("<h", 0) * 4000)
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    browser = find_browser()
    if not browser:
        print("No headless browser found (Edge, Chrome or Chromium).")
        return 2
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="gsb_editor_screens_")
    data = os.path.join(tmp, "data")
    root = os.path.join(data, "quizzes")
    demo = copy.deepcopy(DEMO_QUIZ)
    q2 = demo["rounds"][0]["questions"][1]
    q2.update({"kind": "media", "sound": "media/tune.wav"})
    folder = os.path.join(root, "demo")
    quiz_mod.save(folder, demo)
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    with open(os.path.join(folder, "media", "planet.svg"), "w", encoding="utf-8") as f:
        f.write(PLANET_SVG)
    with open(os.path.join(folder, "media", "tune.wav"), "wb") as f:
        f.write(tiny_wav())

    hub = Hub(data, "none")
    hub.start()
    srv = serve(hub, HostAuth(os.path.join(data, "config")), "127.0.0.1", 0, trust_loopback=True)
    sh = Shooter(browser, srv.server_address[1], a.out, os.path.join(tmp, "profile"))
    checks = []

    def check(what, ok):
        checks.append((what, bool(ok)))
        print(f"{'ok  ' if ok else 'FAIL'} check: {what}", flush=True)

    def ed(**params):
        return "/editor/?test=1&" + urllib.parse.urlencode(params, safe=",:")

    def shot(name, size=LAPTOP, **params):
        sh.shot(name, page=ed(**params), size=size, budget=4000)

    def act(steps, **params):
        """Run actions on the page (headless), return the DOM afterwards."""
        dom = sh.dump(ed(act=";".join(steps), **params), budget=6000)
        err = re.search(r'data-js-error="([^"]*)"', dom)
        check(f"no script error ({steps[0][:40]})", not err)
        return dom

    def load(qid):
        return quiz_mod.load(os.path.join(root, qid))

    try:
        # --- screenshots
        shot("01_home")
        shot("02_buzz_question", open="demo", sel="0,0")
        shot("03_buzz_answer_preview", open="demo", sel="0,0", stage="answer")
        shot("04_picture_sound_question", open="demo", sel="0,1")
        shot("05_multiple_choice", open="demo", sel="1,0")
        shot("06_multiple_choice_answer_preview", open="demo", sel="1,0", stage="answer")
        shot("07_true_false", open="demo", sel="1,1")
        shot("08_round", open="demo", sel="0,-1")
        shot("09_quiz_settings", open="demo", sel="settings")
        shot("10_quiz_settings_full", size="1600,2400", open="demo", sel="settings")
        shot("11_spreadsheet_import", csv="files/quiz-template.csv")
        shot("12_spreadsheet_problems", csv="data:text/csv;charset=utf-8," + urllib.parse.quote(BAD_CSV), csvname="my-questions.csv")
        shot("13_template_opened_1080p", size="1920,1080", tpl="mixed-quiz", sel="1,0")
        shot("13b_template_picture_reveal", tpl="team-quiz-night", sel="0,3")
        offline = "file:///" + os.path.join(HUB, "web", "editor", "index.html").replace("\\", "/").replace("!", "%21") \
            + "?test=1&tpl=kids-party&sel=0,1"
        sh.shot("14_offline_from_a_folder", page=offline, size=LAPTOP, budget=4000)
        dom = sh.dump(offline)
        check("offline: opens a template from a folder", "Kids" in dom and "Save as .zip" in dom and "js-error" not in dom)
        srv.trust_loopback = False
        sh.shot("15_login", page="/editor/", size=LAPTOP)
        srv.trust_loopback = True

        # --- edits on the page reach the quiz files
        act(["fill:textarea[data-bind=text]=Edited on the page", "fill:input[data-bind=answer]=Neptune"], open="demo", sel="0,0")
        time.sleep(0.3)
        q = load("demo")["rounds"][0]["questions"][0]
        check("typing a question and answer autosaves", (q["text"], q["answer"]) == ("Edited on the page", "Neptune"))
        act(["click:[data-act=right][data-v=C]"], open="demo", sel="1,0")
        check("picking the right answer saves", load("demo")["rounds"][1]["questions"][0]["correct"] == "C")
        act(["click:[data-act=setbool][data-key=answer_countdown]", "fill:select[data-set=choice_points]=fixed"], open="demo", sel="settings")
        s = load("demo")["settings"]
        check("settings save (only what differs)", s.get("answer_countdown") is False and s.get("choice_points") == "fixed")
        act(["click:[data-act=addq][data-r=\"1\"]", "fill:textarea[data-bind=text]=Brand new question",
             "click:[data-act=tf][data-v=\"0\"]"], open="demo", sel="1,1")
        nq = load("demo")["rounds"][1]["questions"][-1]
        check("adding a question saves", (nq["text"], nq["type"], nq["correct"]) == ("Brand new question", "truefalse", False))
        act(["click:[data-act=kind][data-v=choice]", "fill:input[data-bind=opt][data-i=\"0\"]=Yes",
             "fill:input[data-bind=opt][data-i=\"1\"]=No", "click:[data-act=optdel]", "click:[data-act=optdel]"], open="demo", sel="0,0")
        q = load("demo")["rounds"][0]["questions"][0]
        check("changing the type to A-D saves", (q["type"], q["options"], q["correct"]) == ("choice", ["Yes", "No"], "A"))

        # --- new quizzes: template, spreadsheet; delete goes to the trash
        act(["click:[data-act=tpl][data-id=kids-party]"])
        check("template makes a new quiz", os.path.isdir(os.path.join(root, "kids-party-quiz")))
        act(["click:[data-act=csv-new]"], csv="files/quiz-template.csv")
        got = load("quiz-template")
        check("spreadsheet template makes a quiz with 11 questions and its special rounds",
              sum(len(r["questions"]) for r in got["rounds"]) == 11 and got["rounds"][1]["questions"][0].get("kind") == "media"
              and [r.get("settings", {}).get("round_kind") for r in got["rounds"]][-2:] == ["speed", "wager"])
        act(["click:[data-act=arm][data-key=\"del:kids-party-quiz\"]", "click:[data-act=delete][data-id=kids-party-quiz]"])
        check("delete (two taps) moves the quiz to the trash",
              not os.path.exists(os.path.join(root, "kids-party-quiz")) and os.listdir(os.path.join(data, "trash")))
        sh.shot("16_home_after_changes", page=ed(), size=LAPTOP)

        # --- optional: make a quiz with AI (a FAKE API on 127.0.0.1, a fake key; never the real API)
        fake = FakeAPI()
        old_url, aiquiz.API_URL = aiquiz.API_URL, fake.url
        keys = aiquiz.KeyStore(os.path.join(data, "config"))
        try:
            host = "/host/?test=1&once=1&vw=390&vh=1000"
            sh.shot("20_host_ai_key_empty", page=host, size="390,1000", budget=3000)
            check("host page: key card shows when no key is saved", "Paste your key" in sh.dump(host, budget=3000))
            sh.shot("17_ai_panel_no_key", page=ed(view="ai", aitopic="Retro video games from the 80s and 90s"), size=LAPTOP)
            keys.set_key(FAKE_KEY)
            sh.shot("18_ai_panel", page=ed(view="ai", aitopic="Retro video games from the 80s and 90s"), size=LAPTOP)
            sh.shot("18b_ai_panel_special_rounds", size="1600,1100", page=ed(
                view="ai", aitopic="Retro video games from the 80s and 90s",
                act="click:[data-act=ai-type][data-v=number];click:[data-act=ai-special][data-v=speed];"
                    "click:[data-act=ai-special][data-v=wager]"))
            sh.shot("21_host_ai_key_saved", page=host, size="390,1000", budget=3000)
            dom = sh.dump(host, budget=3000)
            check("host page: saved key shows only a hint", "sk-ant-…FAKE" in dom and FAKE_KEY not in dom
                  and "Remove the key" in dom)
            dom = act(["click:[data-act=ai-check]"], view="ai", aipaste=AI_PASTE)
            check("AI paste: problems listed per row, with a fix-up message button",
                  "<td>4</td>" in dom and "<td>5</td>" in dom and "fix-up message" in dom and "2 questions found" in dom)
            sh.shot("19_ai_paste_problems", page=ed(view="ai", aipaste=AI_PASTE, act="click:[data-act=ai-check]"),
                    size=LAPTOP)
            before = set(os.listdir(root))
            act(["click:[data-act=ai-make]"], view="ai", aitopic="Retro video games")
            made = [d for d in set(os.listdir(root)) - before]
            ok = len(made) == 1 and sum(len(r["questions"]) for r in quiz_mod.load(os.path.join(root, made[0]))["rounds"]) == 3
            check("AI make (fake API): a 3-question draft is saved as a new quiz", ok)
            check("AI make: the fake API got the key in its header only",
                  fake.requests and fake.requests[-1]["key"] == FAKE_KEY)
            for d in made:
                with open(os.path.join(root, d, "quiz.json"), encoding="utf-8") as f:
                    check("AI make: the key is not in the quiz file", FAKE_KEY not in f.read())
        finally:
            aiquiz.API_URL = old_url
            fake.stop()
    finally:
        srv.shutdown()
        srv.server_close()
        hub.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    shots = [ok for n, ok in sh.taken if not n.startswith("_")]
    print(f"{sum(shots)}/{len(shots)} screenshots, {sum(ok for _, ok in checks)}/{len(checks)} checks ok -> {a.out}")
    return 0 if all(shots) and all(ok for _, ok in checks) else 1


if __name__ == "__main__":
    sys.exit(main())

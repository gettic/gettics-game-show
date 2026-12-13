"""End to end: hub + web server + fake radio over TCP, driven over HTTP like the pages will.
Uses a temporary TEST data folder and a fake password; nothing on screen, no sound."""
import http.client
import json
import os
import threading
import time
import unittest

from helpers import FAKE_PASSWORD, TempDir, write_quiz

from gsb_hub.auth import HostAuth
from gsb_hub.fakeradio import FakeRadio
from gsb_hub.hub import Hub
from gsb_hub.web import serve

MACS = [f"24:6F:28:00:00:{i:02X}" for i in range(1, 4)]


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        write_quiz(self.tmp.path)
        os.makedirs(os.path.join(self.tmp.path, "config"), exist_ok=True)
        with open(os.path.join(self.tmp.path, "config", "host.json"), "w", encoding="utf-8") as f:
            json.dump({"password": FAKE_PASSWORD}, f)
        self.fake = FakeRadio(hb_s=0.2, status_s=0).start()
        for m in MACS:
            self.fake.add_buzzer(m)
        self.hub = Hub(self.tmp.path, f"tcp:127.0.0.1:{self.fake.port}")
        self.hub.start()
        self.auth = HostAuth(os.path.join(self.tmp.path, "config"))
        self.srv = serve(self.hub, self.auth, "127.0.0.1", 0, trust_loopback=False)
        self.port = self.srv.server_address[1]
        self.cookie = None

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.hub.stop()
        self.fake.stop()
        self.tmp.cleanup()

    # --- http helpers ---
    def req(self, method, path, body=None, ctype="application/json", cookie=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode() if ctype == "application/json" else body
            headers["Content-Type"] = ctype
        if cookie and self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        raw = r.read()
        sc = r.getheader("Set-Cookie")
        c.close()
        try:
            obj = json.loads(raw)
        except ValueError:
            obj = raw
        return r.status, obj, sc

    def login(self):
        st, obj, sc = self.req("POST", "/api/login", {"password": FAKE_PASSWORD})
        self.assertEqual(st, 200, obj)
        self.assertIn("HttpOnly", sc)
        self.assertIn("SameSite=Strict", sc)
        self.cookie = sc.split(";")[0]

    def cmd(self, _cmd, **args):
        st, obj, _ = self.req("POST", "/api/cmd", {"cmd": _cmd, "args": args})
        self.assertEqual(st, 200, obj)
        return obj

    def state(self, role="host"):
        st, obj, _ = self.req("GET", f"/api/state?role={role}")
        self.assertEqual(st, 200, obj)
        return obj

    def wait_state(self, pred, timeout=5.0, role="host"):
        end = time.monotonic() + timeout
        s = None
        while time.monotonic() < end:
            s = self.state(role)
            if pred(s):
                return s
            time.sleep(0.02)
        self.fail(f"state never matched; last: {json.dumps(s)[:600]}")

    # --- tests ---
    def test_auth_rules(self):
        self.assertEqual(self.req("GET", "/api/health")[0], 200)
        self.assertEqual(self.req("GET", "/api/state?role=show")[0], 200)
        self.assertEqual(self.req("GET", "/api/state?role=host")[0], 401)
        self.assertEqual(self.req("POST", "/api/cmd", {"cmd": "next"})[0], 401)
        self.assertEqual(self.req("POST", "/api/login", {"password": "wrong"})[0], 401)
        # form posts are refused (CSRF guard)
        st, _, _ = self.req("POST", "/api/login", b"password=x", ctype="application/x-www-form-urlencoded")
        self.assertEqual(st, 400)
        self.login()
        self.assertEqual(self.req("GET", "/api/state?role=host")[0], 200)
        self.req("POST", "/api/logout", {})
        self.assertEqual(self.req("GET", "/api/state?role=host")[0], 401)

    def test_too_many_wrong_passwords_block(self):
        for _ in range(5):
            self.req("POST", "/api/login", {"password": "nope"})
        st, _, _ = self.req("POST", "/api/login", {"password": FAKE_PASSWORD})
        self.assertEqual(st, 429)

    def test_static_files_cannot_escape_the_web_folder(self):
        for p in ("/../gsb_hub/auth.py", "/..%2f..%2fconfig/host.json", "/themes/../../tests/helpers.py"):
            st, _, _ = self.req("GET", p)
            self.assertEqual(st, 404, p)
        st, obj, _ = self.req("GET", "/themes/primetime/theme.json")
        self.assertEqual(st, 200)
        self.assertEqual(obj["fonts"]["display"], "Oswald")

    def test_full_buzz_game_over_the_fake_radio(self):
        self.login()
        self.wait_state(lambda s: s["radio"]["connected"])
        st, obj, _ = self.req("GET", "/api/quizzes")
        self.assertEqual([q["id"] for q in obj["quizzes"]], ["test-quiz"])
        self.cmd("load_quiz", quiz_id="test-quiz")
        # pairing in the lobby, then press to join
        for m in MACS:
            self.fake.request_pair(m)
        self.assertTrue(self.fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values())))
        self.wait_state(lambda s: s["paired"] == 3)
        for m in MACS:
            self.fake.press(m)
        s = self.wait_state(lambda s: len(s["players"]) == 3)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.path, "config", "buzzers.json")))
        self.cmd("rename_player", player=s["players"][0]["id"], name="Anna")
        self.cmd("start")
        self.assertTrue(self.fake.wait_for(lambda f: len(f.commands("arm")) >= 1))
        self.wait_state(lambda s: s["mode"] and s["mode"]["open"])
        b1, b2, b3 = (self.fake.buzzer(m) for m in MACS)
        # b2 arrives first but b3 pressed 80 ms earlier
        self.fake.press(b2.mac, after_ms=300)
        self.fake.press(b3.mac, after_ms=220)
        s = self.wait_state(lambda s: s["mode"]["state"] == "buzzed")
        self.assertEqual(s["mode"]["winner"], b3.bid)
        self.assertEqual(s["mode"]["queue"], [{"player": b2.bid, "gap_ms": 80}])
        self.cmd("judge_right")
        s = self.wait_state(lambda s: s["phase"] == "reveal")
        self.assertEqual({p["id"]: p["score"] for p in s["players"]}[b3.bid], 1000)
        # autosave written
        with open(os.path.join(self.tmp.path, "saves", "current.json"), encoding="utf-8") as f:
            save = json.load(f)
        self.assertEqual({p["id"]: p["score"] for p in save["players"]}[b3.bid], 1000)

    def test_steal_in_a_round_with_its_own_rules_over_the_fake_radio(self):
        import copy
        from helpers import SAMPLE_QUIZ
        from gsb_hub import quiz as quiz_mod
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["rounds"][0]["settings"] = {"wrong_answer": "steal_next", "steal_points_pct": 40, "buzz_points": 500}
        quiz_mod.save(os.path.join(self.tmp.path, "quizzes", "steal-quiz"), q)
        self.login()
        self.wait_state(lambda s: s["radio"]["connected"])
        self.cmd("load_quiz", quiz_id="steal-quiz")
        for m in MACS:
            self.fake.request_pair(m)
        self.assertTrue(self.fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values())))
        self.wait_state(lambda s: s["paired"] == 3)
        for m in MACS:
            self.fake.press(m)
        self.wait_state(lambda s: len(s["players"]) == 3)
        self.cmd("start")
        self.wait_state(lambda s: s["mode"] and s["mode"]["open"])
        b1, b2, b3 = (self.fake.buzzer(m) for m in MACS)
        self.fake.press(b1.mac, after_ms=200)
        self.fake.press(b2.mac, after_ms=260)
        s = self.wait_state(lambda s: s["mode"]["state"] == "buzzed" and len(s["mode"]["queue"]) == 1)
        self.assertEqual(s["mode"]["winner"], b1.bid)
        self.cmd("judge_wrong")
        s = self.wait_state(lambda s: s["mode"]["winner"] == b2.bid)
        self.assertEqual(s["mode"]["steal"], {"on": True, "tries_left": 1, "points": 200})
        show = self.state("show")
        self.assertEqual(show["mode"]["steal"]["points"], 200)
        self.cmd("judge_right")
        s = self.wait_state(lambda s: s["phase"] == "reveal")
        self.assertEqual({p["id"]: p["score"] for p in s["players"]}, {b1.bid: 0, b2.bid: 200, b3.bid: 0})

    def test_choice_round_and_radio_restart_mid_question(self):
        self.login()
        self.wait_state(lambda s: s["radio"]["connected"])
        self.cmd("load_quiz", quiz_id="test-quiz")
        for m in MACS:
            self.fake.request_pair(m)
        self.assertTrue(self.fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values())))
        for m in MACS:
            self.fake.press(m)
        self.wait_state(lambda s: len(s["players"]) == 3)
        self.cmd("goto", round=1, question=0)
        self.assertTrue(self.fake.wait_for(lambda f: any(c["mode"] == "choice" for c in f.commands("arm"))))
        b1, b2, b3 = (self.fake.buzzer(m) for m in MACS)
        self.fake.press(b1.mac, "A", after_ms=900)       # 977.5 -> 980 (1.0 s sat on the 975 rounding edge)
        arms_before = len(self.fake.commands("arm"))
        self.fake.restart()                               # radio reboots mid-question
        self.assertTrue(self.fake.wait_for(lambda f: len(f.commands("arm")) > arms_before, timeout=5))
        self.fake.press(b2.mac, "B", after_ms=2000)        # new round, normal time
        self.fake.repeat_last_press()                     # a repeat must not count twice
        s = self.wait_state(lambda s: s["mode"]["answered_count"] == 2)
        self.cmd("reveal")
        s = self.wait_state(lambda s: s["phase"] == "reveal")
        self.assertEqual(s["mode"]["split"], {"A": 1, "B": 1, "C": 0, "D": 0})
        sc = {p["id"]: p["score"] for p in s["players"]}
        self.assertEqual(sc[b1.bid], 980)
        self.assertEqual(sc[b2.bid], 0)
        self.assertTrue(self.fake.wait_for(lambda f: len(f.commands("reveal")) == 1))

    def test_sse_stream_pushes_changes(self):
        self.login()
        got = []
        ready = threading.Event()

        def reader():
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            c.request("GET", "/api/events?role=show")
            r = c.getresponse()
            self.assertEqual(r.getheader("Content-Type").split(";")[0], "text/event-stream")
            ready.set()
            try:
                while len(got) < 3:
                    line = r.fp.readline()
                    if not line:
                        break
                    if line.startswith(b"data: "):
                        got.append(json.loads(line[6:]))
                        if got[-1].get("quiz"):
                            break
            except OSError:
                pass
            c.close()

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        self.assertTrue(ready.wait(5))
        self.cmd("load_quiz", quiz_id="test-quiz")
        t.join(5)
        self.assertTrue(got, "no SSE data")
        self.assertEqual(got[-1]["quiz"]["title"], "Test quiz")
        self.assertNotIn("buzzers", got[-1])          # show role gets no host-only data

    def test_resume_game_after_restart(self):
        self.login()
        self.cmd("load_quiz", quiz_id="test-quiz")
        for m in MACS:
            self.fake.request_pair(m)
        self.assertTrue(self.fake.wait_for(lambda f: all(b.bid for b in f.buzzers.values())))
        self.fake.press(MACS[0])
        self.wait_state(lambda s: len(s["players"]) == 1)
        pid = self.state()["players"][0]["id"]
        self.cmd("adjust_score", player=pid, delta=420)
        self.wait_state(lambda s: s["players"][0]["score"] == 420)
        time.sleep(0.2)
        # "power cut": a brand-new hub on the same data folder
        self.srv.shutdown(); self.srv.server_close(); self.hub.stop()
        self.hub = Hub(self.tmp.path, "none")
        self.hub.start()
        self.srv = serve(self.hub, self.auth, "127.0.0.1", 0, trust_loopback=False)
        self.port = self.srv.server_address[1]
        st, obj, _ = self.req("GET", "/api/quizzes")
        self.assertTrue(obj["saved_game"])
        self.cmd("resume_game")
        s = self.state()
        self.assertEqual(s["players"][0]["score"], 420)
        self.assertEqual(self.hub.game.pairs.get(MACS[0]), pid)      # pairing table kept too
        self.assertFalse(s["radio"]["connected"])

    def raw_get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path)
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), body

    def test_show_page_and_theme_assets_are_served(self):
        for path, ctype in (("/", "text/html"), ("/host/", "text/html"), ("/host/host.js", "application/javascript"),
                            ("/host/host.css", "text/css"),
                            ("/show/", "text/html"), ("/show/show.js", "application/javascript"),
                            ("/show/show.css", "text/css"), ("/common/client.js", "application/javascript"),
                            ("/themes/primetime/theme.css", "text/css"),
                            ("/themes/primetime/background.jpg", "image/jpeg"),
                            ("/themes/_fonts/oswald/Oswald-VF.ttf", "font/ttf"),
                            ("/themes/_fonts/oswald/OFL.txt", "text/plain"),
                            ("/themes/primetime/sounds/buzz.wav", "audio/wav")):
            st, ct, body = self.raw_get(path)
            self.assertEqual(st, 200, path)
            self.assertTrue(ct.startswith(ctype), f"{path}: {ct}")
            self.assertGreater(len(body), 100, path)

    def test_static_files_revalidate_and_api_is_never_cached(self):
        def get(path, headers=None):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            c.request("GET", path, headers=headers or {})
            r = c.getresponse()
            body = r.read()
            c.close()
            return r, body
        r, body = get("/show/show.css")
        self.assertEqual((r.status, r.getheader("Cache-Control")), (200, "no-cache"))
        etag, lm = r.getheader("ETag"), r.getheader("Last-Modified")
        self.assertTrue(etag and lm)
        r, body = get("/show/show.css", {"If-None-Match": etag})
        self.assertEqual((r.status, body), (304, b""))
        self.assertEqual(r.getheader("ETag"), etag)
        r, body = get("/show/show.css", {"If-Modified-Since": lm})
        self.assertEqual(r.status, 304)
        r, body = get("/show/show.css", {"If-None-Match": '"something-else"', "If-Modified-Since": lm})
        self.assertEqual(r.status, 200)                      # the ETag wins: a changed file is sent again
        self.assertGreater(len(body), 100)
        r, _ = get("/api/state?role=show")
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertIsNone(r.getheader("ETag"))

    def upload(self, path, data, header=True, cookie=True):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Content-Type": "application/octet-stream"}
        if header:
            h["X-GSB-Upload"] = "1"
        if cookie and self.cookie:
            h["Cookie"] = self.cookie
        c.request("POST", path, body=data, headers=h)
        r = c.getresponse()
        obj = json.loads(r.read() or b"{}")
        c.close()
        return r.status, obj

    def test_editor_api(self):
        st, _, _ = self.req("GET", "/api/quiz?id=test-quiz")
        self.assertEqual(st, 401)
        self.assertEqual(self.upload("/api/quiz/media?id=test-quiz&name=a.png", b"x")[0], 401)
        self.login()
        self.assertEqual(self.upload("/api/quiz/media?id=test-quiz&name=a.png", b"x", header=False)[0], 400)
        st, got, _ = self.req("GET", "/api/quiz?id=test-quiz")
        self.assertEqual((st, got["errors"]), (200, []))
        quiz = got["quiz"]
        # picture upload, then the show can fetch it (sandboxed)
        st, up = self.upload("/api/quiz/media?id=test-quiz&name=Planet.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")
        self.assertEqual((st, up["path"]), (200, "media/Planet.svg"))
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/media/test-quiz/media/Planet.svg")
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual(r.status, 200)
        self.assertIn("sandbox", r.getheader("Content-Security-Policy"))
        self.assertEqual(self.upload("/api/quiz/media?id=test-quiz&name=x.html", b"<script>")[0], 400)
        # save as a new quiz, with a work-in-progress problem
        quiz["title"] = "Copy of test"
        quiz["rounds"][0]["questions"][0]["picture"] = "media/Planet.svg"
        st, saved, _ = self.req("POST", "/api/quiz/save", {"quiz": quiz})
        self.assertEqual((st, saved["id"], saved["errors"]), (200, "copy-of-test", []))
        quiz["rounds"][0]["questions"][1]["type"] = "nonsense"
        st, saved, _ = self.req("POST", "/api/quiz/save", {"id": "copy-of-test", "quiz": quiz})
        self.assertEqual(st, 200)
        self.assertTrue(saved["errors"])
        self.assertEqual(self.req("POST", "/api/quiz/save", {"id": "../x", "quiz": quiz})[0], 400)
        # export -> import gives a third quiz with the picture
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/api/quiz/export?id=test-quiz", headers={"Cookie": self.cookie})
        r = c.getresponse()
        z = r.read()
        c.close()
        self.assertEqual(r.getheader("Content-Type"), "application/zip")
        st, imp = self.upload("/api/quiz/import", z)
        self.assertEqual((st, imp["id"]), (200, "test-quiz-2"))
        self.assertEqual(self.upload("/api/quiz/import", b"not a zip")[0], 400)
        # a quiz on the show can't be deleted; another one goes to the trash
        self.cmd("load_quiz", quiz_id="test-quiz")
        st, obj, _ = self.req("POST", "/api/quiz/delete", {"id": "test-quiz"})
        self.assertEqual(st, 400)
        self.assertIn("loaded", obj["error"])
        self.assertEqual(self.req("POST", "/api/quiz/delete", {"id": "test-quiz-2"})[0], 200)
        self.assertTrue(os.listdir(os.path.join(self.tmp.path, "trash")))
        ids = [q["id"] for q in self.req("GET", "/api/quizzes")[1]["quizzes"]]
        self.assertEqual(ids, ["copy-of-test", "test-quiz"])

    def test_system_info_and_update_request(self):
        old = os.environ.pop("GSB_RUN_DIR", None)
        try:
            self.assertEqual(self.req("GET", "/api/system")[0], 401)
            self.assertEqual(self.req("POST", "/api/system/update", {})[0], 401)
            self.login()
            st, info, _ = self.req("GET", "/api/system")
            self.assertEqual((st, info["on_box"], info["busy"]), (200, False, False))
            st, obj, _ = self.req("POST", "/api/system/update", {})          # a PC test run: not on the box
            self.assertEqual(st, 400)
            self.assertIn("only work on the hub itself", obj["error"])
            run = os.path.join(self.tmp.path, "run")
            os.makedirs(run)
            os.environ["GSB_RUN_DIR"] = run
            with open(os.path.join(run, "update.json"), "w") as f:
                json.dump({"state": "failed", "msg": "old", "time": 0}, f)
            st, obj, _ = self.req("POST", "/api/system/update", {})
            self.assertEqual(st, 200, obj)
            self.assertTrue(obj["busy"])
            with open(os.path.join(run, "update-request")) as f:
                self.assertEqual(json.load(f)["source"], "online")
            self.assertFalse(os.path.exists(os.path.join(run, "update.json")))   # the old result is cleared
            self.assertEqual(self.req("POST", "/api/system/update", {})[0], 400)  # already asked for
        finally:
            os.environ.pop("GSB_RUN_DIR", None)
            if old is not None:
                os.environ["GSB_RUN_DIR"] = old

    def test_power_request(self):
        """Switch off / restart only drops a one-word request file (gsb-power.service does it as root on the box)."""
        old = os.environ.pop("GSB_RUN_DIR", None)
        try:
            self.assertEqual(self.req("POST", "/api/system/power", {"action": "poweroff"})[0], 401)
            self.login()
            st, obj, _ = self.req("POST", "/api/system/power", {"action": "poweroff"})   # a PC: nothing happens
            self.assertEqual(st, 400)
            self.assertIn("only works on the hub itself", obj["error"])
            run = os.path.join(self.tmp.path, "run_power")
            os.makedirs(run)
            os.environ["GSB_RUN_DIR"] = run
            self.assertEqual(self.req("POST", "/api/system/power", {"action": "rm -rf /"})[0], 400)
            self.assertFalse(os.path.exists(os.path.join(run, "power-request")))
            st, obj, _ = self.req("POST", "/api/system/power", {"action": "reboot"})
            self.assertEqual((st, obj["power"]), (200, "reboot"), obj)
            with open(os.path.join(run, "power-request")) as f:
                self.assertEqual(f.read(), "reboot\n")
            self.assertEqual(self.req("GET", "/api/system")[1]["power"], "reboot")
            os.remove(os.path.join(run, "power-request"))
            with open(os.path.join(run, "update.json"), "w") as f:              # not while an update runs
                json.dump({"state": "installing", "msg": "x", "time": time.time()}, f)
            st, obj, _ = self.req("POST", "/api/system/power", {"action": "poweroff"})
            self.assertEqual(st, 400)
            self.assertIn("update is running", obj["error"])
            self.assertFalse(os.path.exists(os.path.join(run, "power-request")))
        finally:
            os.environ.pop("GSB_RUN_DIR", None)
            if old is not None:
                os.environ["GSB_RUN_DIR"] = old

    def test_folder_without_slash_redirects(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", "/host")
        r = c.getresponse()
        r.read()
        c.close()
        self.assertEqual((r.status, r.getheader("Location")), (301, "/host/"))

    def test_media_serves_only_the_media_folder(self):
        media = os.path.join(self.tmp.path, "quizzes", "test-quiz", "media")
        os.makedirs(media, exist_ok=True)
        with open(os.path.join(media, "pic.svg"), "w", encoding="utf-8") as f:
            f.write("<svg xmlns='http://www.w3.org/2000/svg'/>" + " " * 200)
        st, ct, _ = self.raw_get("/media/test-quiz/media/pic.svg")
        self.assertEqual((st, ct), (200, "image/svg+xml"))
        for p in ("/media/test-quiz/quiz.json", "/media/test-quiz/media/../quiz.json",
                  "/media/test-quiz/media/..%2fquiz.json", "/media/../config/host.json", "/media/x"):
            self.assertEqual(self.raw_get(p)[0], 404, p)

    def test_bad_commands_give_clear_errors(self):
        self.login()
        st, obj, _ = self.req("POST", "/api/cmd", {"cmd": "start"})
        self.assertEqual(st, 400)
        self.assertIn("no quiz", obj["error"])
        st, obj, _ = self.req("POST", "/api/cmd", {"cmd": "load_quiz", "args": {"quiz_id": "../x"}})
        self.assertEqual(st, 400)
        st, obj, _ = self.req("POST", "/api/cmd", {"cmd": "sim_press", "args": {"player": 1}})
        self.assertEqual(st, 400)
        self.assertIn("dev mode", obj["error"])


if __name__ == "__main__":
    unittest.main()

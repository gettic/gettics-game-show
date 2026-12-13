"""The optional AI quiz maker, against a FAKE Anthropic API on 127.0.0.1 (never the real one: it costs money).
Fake keys only. Checks the request we send, every way an answer can go wrong, and that the key never leaks."""
import http.client
import io
import json
import os
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from helpers import FAKE_PASSWORD, TempDir, write_quiz

from gsb_hub import aiquiz
from gsb_hub.auth import HostAuth
from gsb_hub.hub import Hub
from gsb_hub.web import serve

FAKE_KEY = "sk-ant-FAKE-test-key-not-real-1234"


def good_answer(questions=None, title="Retro games"):
    qs = questions or [
        {"type": "buzz", "text": "Which plumber first appeared in Donkey Kong?", "answer": "Mario", "options": [],
         "correct": "", "notes": "Originally called Jumpman", "media_idea": ""},
        {"type": "choice", "text": "Which console came first?", "answer": "",
         "options": ["Atari 2600", "NES", "Mega Drive", "PlayStation"], "correct": "A", "notes": "",
         "media_idea": "A photo of the Atari 2600"},
        {"type": "truefalse", "text": "Tetris was made in the Soviet Union.", "answer": "", "options": [],
         "correct": "true", "notes": "", "media_idea": ""},
    ]
    return {"title": title, "rounds": [{"title": "Warm-up", "questions": qs}]}


class FakeAPI:
    """Answers POST /v1/messages with whatever the test sets; remembers what it got."""

    def __init__(self):
        self.status, self.body, self.requests = 200, {}, []
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                api.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                                     "body": json.loads(self.rfile.read(n))})
                data = json.dumps(api.body).encode()
                self.send_response(api.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1/messages"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def answer(self, data, stop="end_turn", thinking=True):
        content = ([{"type": "thinking", "thinking": "", "signature": "x"}] if thinking else []) + \
                  [{"type": "text", "text": json.dumps(data) if not isinstance(data, str) else data}]
        self.status = 200
        self.body = {"id": "msg_fake", "type": "message", "role": "assistant", "content": content,
                     "stop_reason": stop, "usage": {"input_tokens": 1, "output_tokens": 1}}

    def error(self, status, kind="x_error"):
        self.status = status
        self.body = {"type": "error", "error": {"type": kind, "message": "fake"}}

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class AITest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.api = FakeAPI()
        self.old_url = aiquiz.API_URL
        aiquiz.API_URL = self.api.url               # never the real API
        self.keys = aiquiz.KeyStore(os.path.join(self.tmp.path, "config"))

    def tearDown(self):
        aiquiz.API_URL = self.old_url
        self.api.stop()
        self.tmp.cleanup()

    def opts(self, **kw):
        o = {"topic": "Retro video games", "count": 3, "rounds": 1, "types": ["buzz", "choice", "truefalse"],
             "level": "adults", "language": "English"}
        o.update(kw)
        return o

    # ---- the key
    def test_key_store(self):
        self.assertEqual(self.keys.info()["has_key"], False)
        for bad in ("", "hello", "sk-ant-", "sk-ant-has space", "sk-ant-" + "x" * 400, None, 5):
            with self.assertRaises(aiquiz.AIError):
                self.keys.set_key(bad)
        info = self.keys.set_key("  " + FAKE_KEY + "\n")
        self.assertEqual((info["has_key"], info["hint"], info["model"]), (True, "sk-ant-…1234", "claude-opus-5-5"))
        self.assertNotIn(FAKE_KEY, json.dumps(info))
        if os.name == "posix":
            self.assertEqual(os.stat(self.keys.path).st_mode & 0o777, 0o600)
        self.assertEqual(self.keys.set_model("claude-test-9")["model"], "claude-test-9")
        with self.assertRaises(aiquiz.AIError):
            self.keys.set_model("Bad Model!")
        self.assertEqual(self.keys.set_model("")["model"], aiquiz.DEFAULT_MODEL)
        self.assertEqual(self.keys.scrub("x " + FAKE_KEY + " y"), "x [key] y")
        self.assertFalse(self.keys.remove_key()["has_key"])
        self.assertFalse(os.path.exists(self.keys.path))

    # ---- request and answer
    def test_request_and_good_answer(self):
        self.keys.set_key(FAKE_KEY)
        self.api.answer(good_answer())
        r = aiquiz.make(self.keys, self.opts())
        self.assertEqual((r["count"], r["errors"], r["media_ideas"]), (3, [], 1))
        q = r["quiz"]["rounds"][0]["questions"]
        self.assertEqual((q[0]["type"], q[0]["answer"]), ("buzz", "Mario"))
        self.assertEqual((q[1]["correct"], len(q[1]["options"])), ("A", 4))
        self.assertIn("Media idea: A photo of the Atari 2600", q[1]["notes"])
        self.assertIs(q[2]["correct"], True)
        self.assertEqual((q[1]["picture"], q[1]["sound"]), (None, None))      # never a made-up file name
        req = self.api.requests[-1]
        self.assertEqual(req["path"], "/v1/messages")
        h, b = req["headers"], req["body"]
        self.assertEqual((h["x-api-key"], h["anthropic-version"], h["content-type"]),
                         (FAKE_KEY, "2026-10-21", "application/json"))
        self.assertEqual((b["model"], b["max_tokens"], b["thinking"]), ("claude-opus-5-5", 16000, {"type": "adaptive"}))
        self.assertEqual(b["output_config"]["effort"], "medium")
        self.assertEqual(b["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(b["output_config"]["format"]["schema"], aiquiz.SCHEMA)
        for banned in ("temperature", "top_p", "top_k", "tool_choice", "tools"):
            self.assertNotIn(banned, b)
        self.assertEqual([m["role"] for m in b["messages"]], ["user"])          # no assistant prefill
        self.assertIn("Retro video games", b["messages"][0]["content"])
        self.assertIn("exactly 3", b["messages"][0]["content"])

    def test_schema_uses_only_supported_keywords(self):
        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "object":
                    self.assertIs(node.get("additionalProperties"), False)
                    self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
                for k in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems", "pattern"):
                    self.assertNotIn(k, node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(aiquiz.SCHEMA)

    def test_bad_answers_become_problems_not_crashes(self):
        self.keys.set_key(FAKE_KEY)
        bad = good_answer([
            {"type": "choice", "text": "Pick one", "answer": "", "options": ["Only one"], "correct": "C", "notes": "",
             "media_idea": ""},
            {"type": "truefalse", "text": "", "answer": "", "options": [], "correct": "", "notes": "",
             "media_idea": ""}])
        self.api.answer(bad, thinking=False)
        r = aiquiz.make(self.keys, self.opts())
        self.assertGreaterEqual(len(r["errors"]), 3)
        self.assertTrue(any("fill in 2 to 4 answers" in e for e in r["errors"]))

    def test_stop_reasons_and_broken_answers(self):
        self.keys.set_key(FAKE_KEY)
        cases = [("refusal", good_answer(), "declined"), ("max_tokens", good_answer(), "cut off"),
                 ("pause_turn", good_answer(), "stopped early"), ("end_turn", "{not json", "right format")]
        for stop, data, want in cases:
            self.api.answer(data, stop=stop)
            with self.assertRaisesRegex(aiquiz.AIError, want):
                aiquiz.make(self.keys, self.opts())
        self.api.status, self.api.body = 200, {"stop_reason": "end_turn", "content": []}
        with self.assertRaisesRegex(aiquiz.AIError, "no quiz"):
            aiquiz.make(self.keys, self.opts())

    def test_http_errors_in_plain_words(self):
        self.keys.set_key(FAKE_KEY)
        for status, want in ((401, "wasn't accepted"), (402, "billing"), (403, "can't do this"), (404, "Unknown AI model"),
                             (429, "Wait a minute"), (500, "busy"), (529, "busy"), (504, "busy"),
                             (400, "said no")):
            self.api.error(status)
            with self.assertRaisesRegex(aiquiz.AIError, want, msg=str(status)):
                aiquiz.make(self.keys, self.opts())
        # the key is scrubbed even if an error somehow carried it
        self.api.error(400, kind=FAKE_KEY)
        with self.assertRaises(aiquiz.AIError) as cm:
            aiquiz.make(self.keys, self.opts())
        self.assertNotIn(FAKE_KEY, str(cm.exception))

    def test_no_internet(self):
        self.keys.set_key(FAKE_KEY)
        self.api.stop()
        with self.assertRaisesRegex(aiquiz.AIError, "No internet.*LAN cable"):
            aiquiz.make(self.keys, self.opts())
        self.api = FakeAPI()                       # for tearDown

    def test_options_and_no_key(self):
        with self.assertRaisesRegex(aiquiz.AIError, "No AI key"):
            aiquiz.make(self.keys, self.opts())
        self.keys.set_key(FAKE_KEY)
        for bad, want in (({"topic": " "}, "topic"), ({"count": 99}, "1 to 40"), ({"count": "x"}, "numbers")):
            with self.assertRaisesRegex(aiquiz.AIError, want):
                aiquiz.make(self.keys, self.opts(**bad))
        o = aiquiz.check_options(self.opts(rounds=50, types=["nonsense"], level="nope"))
        self.assertEqual((o["rounds"], o["types"], o["level"]["id"]), (3, list(aiquiz.DEFAULT_TYPES), "adults"))
        self.assertNotIn("number", aiquiz.DEFAULT_TYPES)                      # closest number only when asked for
        self.assertEqual(o["specials"], [])
        self.assertEqual(self.api.requests, [])                                 # nothing was sent

    # ---- closest number, special rounds, categories
    def test_special_rounds_options(self):
        o = aiquiz.check_options(self.opts(count=10, types=["number", "buzz"],
                                           specials=["wager", "speed", "nonsense", "lightning"]))
        self.assertEqual([sp["id"] for sp in o["specials"]], ["speed", "lightning", "wager"])   # the show's order
        self.assertEqual(o["types"], ["buzz", "number"])
        self.assertEqual({sp["id"]: sp["count"] for sp in aiquiz.SPECIALS},
                         {"speed": 10, "elimination": 8, "lightning": 5, "wager": 1})
        # the 40-question limit counts the special rounds too: 24 + 16 is fine, 25 + 16 is not
        aiquiz.check_options(self.opts(count=24, specials=["speed", "lightning", "wager"]))
        with self.assertRaisesRegex(aiquiz.AIError, "The special rounds use 16 questions, so ask for 1 to 24\\."):
            aiquiz.check_options(self.opts(count=25, specials=["speed", "lightning", "wager"]))
        with self.assertRaisesRegex(aiquiz.AIError, "ask for 1 to 16"):
            aiquiz.check_options(self.opts(count=33, specials=["speed", "elimination", "lightning", "wager"]))
        self.assertEqual(aiquiz.check_options(self.opts(specials="speed"))["specials"], [])   # not a list: ignored
        self.assertEqual(aiquiz.wager_types(["buzz"]), ["choice"])
        self.assertEqual(aiquiz.wager_types(["buzz", "number", "truefalse"]), ["truefalse", "number"])

    def test_request_asks_for_special_rounds_and_numbers(self):
        o = aiquiz.check_options(self.opts(count=6, rounds=2, types=["buzz", "number"],
                                           specials=["elimination", "wager"]))
        user = aiquiz.build_request(o, "m")["messages"][0]["content"]
        self.assertIn("exactly 6 in 2 normal round(s)", user)
        self.assertIn("closest number", user)
        self.assertIn("Elimination (elimination): exactly 8 questions", user)
        self.assertIn("Final wager (wager): exactly 1 question,", user)
        self.assertIn("type closest number", user)                           # the only chosen A-D kind
        self.assertLess(user.index("(elimination)"), user.index("(wager)"))
        self.assertIn("In total exactly 15 questions", user)
        self.assertNotIn("(speed)", user)
        plain = aiquiz.build_request(aiquiz.check_options(self.opts()), "m")["messages"][0]["content"]
        self.assertNotIn("special rounds", plain)
        for word in ("kind", "number", "category"):
            self.assertIn(word, aiquiz.SYSTEM)

    def test_schema_has_kinds_numbers_and_categories(self):
        rnd = aiquiz.SCHEMA["properties"]["rounds"]["items"]
        self.assertEqual(rnd["properties"]["kind"]["enum"], ["normal", "speed", "elimination", "lightning", "wager"])
        q = rnd["properties"]["questions"]["items"]
        self.assertIn("number", q["properties"]["type"]["enum"])
        self.assertIn("category", q["required"])
        self.assertIn("kind", rnd["required"])

    def test_numbers_kinds_and_categories_become_a_playable_quiz(self):
        def q(**kw):
            base = {"type": "buzz", "text": "Q?", "answer": "", "options": [], "correct": "", "category": "",
                    "notes": "", "media_idea": ""}
            base.update(kw)
            return base
        data = {"title": "Mix", "rounds": [
            {"title": "Warm-up", "kind": "normal", "questions": [
                q(type="number", text="How many bones?", answer="206"),
                q(type="number", text="How far?", answer="12 000"),
                q(type="number", text="Pi?", answer="3,14")]},
            {"title": "Fast", "kind": "speed", "questions": [q(answer="Rome")]},
            {"title": "Out", "kind": "elimination", "questions": [q(answer="x")]},
            {"title": "Bonus", "kind": "lightning", "questions": [q(type="truefalse", correct="true")]},
            {"title": "Final", "kind": "wager", "questions": [
                q(type="choice", options=["A1", "B1"], correct="B", category="  Space   travel ")]},
            {"title": "Odd", "kind": "turbo", "questions": [q(answer="y")]},
        ]}
        quiz, errors, warnings, ideas = aiquiz.to_quiz(data, "fallback")
        self.assertEqual(errors, [])
        r = quiz["rounds"]
        self.assertEqual([x.get("settings", {}).get("round_kind", "normal") for x in r],
                         ["normal", "speed", "elimination", "lightning", "wager", "normal"])
        nums = r[0]["questions"]
        self.assertEqual([n["answer"] for n in nums], [206, 12000, 3.14])
        from gsb_hub import numranges
        for n in nums:
            self.assertEqual(len(n["ranges"]), 4)
            self.assertIsNone(numranges.problem(n["ranges"]))
            self.assertIsNotNone(numranges.index_of(n["ranges"], n["answer"]))
            self.assertEqual(n["ranges"], numranges.make(n["answer"], 4, n["id"]))   # same as the editor preview
        self.assertEqual(r[4]["questions"][0]["category"], "Space travel")
        self.assertNotIn("category", r[0]["questions"][0])
        # a number the AI got wrong is a problem to fix in the editor, not a crash
        bad = {"title": "x", "rounds": [{"title": "R", "kind": "normal", "questions": [
            q(type="number", answer="about a thousand")]}]}
        quiz, errors, _, _ = aiquiz.to_quiz(bad, "x")
        self.assertTrue(any("type the right number" in e for e in errors), errors)
        self.assertIsNone(quiz["rounds"][0]["questions"][0]["answer"])

    def test_special_rounds_through_make(self):
        self.keys.set_key(FAKE_KEY)
        self.api.answer({"title": "T", "rounds": [
            {"title": "R1", "kind": "normal", "questions": [
                {"type": "number", "text": "Year of the Moon landing?", "answer": "1969", "options": [], "correct": "",
                 "category": "", "notes": "", "media_idea": ""}]},
            {"title": "Final wager", "kind": "wager", "questions": [
                {"type": "truefalse", "text": "The Sun is a star.", "answer": "", "options": [], "correct": "true",
                 "category": "Space", "notes": "", "media_idea": ""}]}]})
        r = aiquiz.make(self.keys, self.opts(count=1, types=["number"], specials=["wager"]))
        self.assertEqual((r["count"], r["errors"]), (2, []))
        self.assertEqual(r["quiz"]["rounds"][1]["settings"], {"round_kind": "wager"})
        self.assertIn("Final wager (wager)", self.api.requests[-1]["body"]["messages"][0]["content"])


class AIServerTest(unittest.TestCase):
    """Through the real web server: login rules, and the key never leaves the box's config file."""

    def setUp(self):
        self.tmp = TempDir()
        write_quiz(self.tmp.path)
        os.makedirs(os.path.join(self.tmp.path, "config"), exist_ok=True)
        with open(os.path.join(self.tmp.path, "config", "host.json"), "w", encoding="utf-8") as f:
            json.dump({"password": FAKE_PASSWORD}, f)
        self.log = []
        self.hub = Hub(self.tmp.path, "none", log=self.log.append)
        self.hub.start()
        self.auth = HostAuth(os.path.join(self.tmp.path, "config"))
        self.srv = serve(self.hub, self.auth, "127.0.0.1", 0, trust_loopback=True)   # like the box itself
        self.port = self.srv.server_address[1]
        self.api = FakeAPI()
        self.old_url = aiquiz.API_URL
        aiquiz.API_URL = self.api.url
        self.cookie = None
        self.seen = []                             # every response body, to look for the key afterwards

    def tearDown(self):
        aiquiz.API_URL = self.old_url
        self.api.stop()
        self.srv.shutdown()
        self.srv.server_close()
        self.hub.stop()
        self.tmp.cleanup()

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if self.cookie:
            headers["Cookie"] = self.cookie
        c.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=headers)
        r = c.getresponse()
        raw = r.read()
        sc = r.getheader("Set-Cookie")
        c.close()
        self.seen.append(raw)
        try:
            return r.status, json.loads(raw), sc
        except ValueError:
            return r.status, raw, sc

    def test_key_flow_and_no_leaks(self):
        st, info, _ = self.req("GET", "/api/ai")              # the box itself may look (loopback)
        self.assertEqual((st, info["has_key"]), (200, False))
        st, obj, _ = self.req("POST", "/api/ai/key", {"key": FAKE_KEY})
        self.assertEqual(st, 401, "changing the key needs a real login, not just being the box")
        st, obj, sc = self.req("POST", "/api/login", {"password": FAKE_PASSWORD})
        self.cookie = sc.split(";")[0]
        st, obj, _ = self.req("POST", "/api/ai/key", {"key": FAKE_KEY})
        self.assertEqual((st, obj["has_key"], obj["hint"]), (200, True, "sk-ant-…1234"))
        self.assertEqual(self.req("POST", "/api/ai/key", {"key": "nope"})[0], 400)
        # make a quiz through the fake API, save it, export it
        self.api.answer(good_answer())
        st, made, _ = self.req("POST", "/api/ai/make", {"topic": "Retro games", "count": 3})
        self.assertEqual((st, made["count"]), (200, 3), made)
        st, saved, _ = self.req("POST", "/api/quiz/save", {"quiz": made["quiz"]})
        self.assertEqual(st, 200, saved)
        st, raw, _ = self.req("GET", "/api/quiz/export?id=" + saved["id"])
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for n in z.namelist():
                self.assertNotIn(FAKE_KEY.encode(), z.read(n), n)
        self.api.error(401)
        st, obj, _ = self.req("POST", "/api/ai/make", {"topic": "Retro games", "count": 3})
        self.assertEqual(st, 400)
        for path in ("/api/state?role=host", "/api/state?role=show", "/api/quizzes", "/api/system", "/api/ai",
                     "/api/settings", "/api/quiz?id=" + saved["id"]):
            self.req("GET", path)
        self.assertEqual(self.api.requests[0]["headers"]["x-api-key"], FAKE_KEY)  # it did go to the (fake) API
        for raw in self.seen:
            self.assertNotIn(FAKE_KEY.encode(), raw if isinstance(raw, bytes) else str(raw).encode())
        self.assertNotIn(FAKE_KEY, "\n".join(map(str, self.log)))
        # only the config file holds it; no other file in the data folder
        for dirpath, _, files in os.walk(self.tmp.path):
            for fn in files:
                p = os.path.join(dirpath, fn)
                if os.path.abspath(p) == os.path.abspath(os.path.join(self.tmp.path, "config", "anthropic.json")):
                    continue
                with open(p, "rb") as f:
                    self.assertNotIn(FAKE_KEY.encode(), f.read(), p)
        st, obj, _ = self.req("POST", "/api/ai/key/remove", {})
        self.assertEqual((st, obj["has_key"]), (200, False))

    def test_needs_login_from_another_device(self):
        srv = serve(self.hub, self.auth, "127.0.0.1", 0, trust_loopback=False)
        try:
            port, self.port = self.port, srv.server_address[1]
            self.assertEqual(self.req("GET", "/api/ai")[0], 401)
            self.assertEqual(self.req("POST", "/api/ai/make", {"topic": "x"})[0], 401)
            self.port = port
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()

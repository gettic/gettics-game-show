"""The editor's JavaScript (spreadsheet import, zip) run in headless Edge/Chrome; skipped when no browser is found
(e.g. on the Pi or in WSL). Also: the editor's generated files are up to date."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

from helpers import TempDir

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "tools"))

import make_editor_files  # noqa: E402
from show_screens import Shooter, find_browser  # noqa: E402

from gsb_hub.auth import HostAuth  # noqa: E402
from gsb_hub.hub import Hub  # noqa: E402
from gsb_hub.web import serve  # noqa: E402


class GeneratedFilesTest(unittest.TestCase):
    def test_editor_files_are_up_to_date(self):
        self.assertEqual(make_editor_files.out_of_date(), [], "run: python tools/make_editor_files.py")

    def test_xlsx_template_is_a_proper_workbook(self):
        import io
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(make_editor_files.xlsx_bytes()))
        names = set(z.namelist())
        self.assertTrue({"[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/styles.xml"} <= names)
        from xml.dom import minidom
        for n in names:
            minidom.parseString(z.read(n))            # every part is well-formed XML
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
        for col in make_editor_files.COLUMNS:
            self.assertIn(f">{col}</t>", sheet)
        self.assertEqual(len(re.findall(r"<row ", sheet)), 1 + len(make_editor_files.EXAMPLES))
        for row in make_editor_files.EXAMPLES + list(make_editor_files.AI_EXAMPLES.values()) \
                + list(make_editor_files.AI_SPECIAL_EXAMPLES.values()) + list(make_editor_files.AI_WAGER_EXAMPLES.values()):
            self.assertEqual(len(row), len(make_editor_files.COLUMNS), row)
        helped = " ".join(h[0] for h in make_editor_files.HELP)
        for col in ("round kind", "category"):
            self.assertIn(col, helped)


class TemplatesTest(unittest.TestCase):
    """The quiz templates: all playable, and a template's picture travels with it (in data.js)."""

    def test_templates_with_a_picture(self):
        from gsb_hub import quiz as quiz_mod
        from gsb_hub import quizcheck
        tdir = os.path.join(HUB, "quiz-templates")
        names = sorted(os.listdir(tdir))
        self.assertTrue({"team-quiz-night", "grand-finale"} <= set(names))
        for n in names:
            res = quizcheck.check(os.path.join(tdir, n))
            self.assertEqual((res["errors"], res["warnings"]), ([], []), n)     # no missing pictures either
        team = quiz_mod.load(os.path.join(tdir, "team-quiz-night"))
        self.assertEqual((team["settings"]["teams"], team["settings"]["wrong_answer"]), (2, "steal_next"))
        types = [q["type"] for r in team["rounds"] for q in r["questions"]]
        self.assertIn("picture_reveal", types)
        self.assertIn("number", types)
        self.assertEqual(team["rounds"][-1]["settings"], {"round_kind": "wager"})
        self.assertTrue(team["rounds"][-1]["questions"][0]["category"])
        final = quiz_mod.load(os.path.join(tdir, "grand-finale"))
        self.assertEqual([r.get("settings", {}).get("round_kind") for r in final["rounds"]],
                         ["speed", "elimination", "lightning", "wager"])
        self.assertEqual([len(r["questions"]) for r in final["rounds"]], [8, 6, 5, 1])
        self.assertEqual(final["rounds"][-1]["questions"][0]["type"], "number")
        # the picture: small, a real JPEG, and in template-media/<id>.js as a data: URL so a new quiz gets a copy;
        # data.js only names that file (the editor loads it when the template is picked)
        pic = os.path.join(tdir, "team-quiz-night", "media", "lighthouse.jpg")
        with open(pic, "rb") as f:
            raw = f.read()
        self.assertTrue(raw.startswith(b"\xff\xd8\xff") and len(raw) < 300 * 1024, len(raw))
        text = make_editor_files.data_js().decode("utf-8")
        data = json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))
        by_id = {t["id"]: t for t in data["templates"]}
        self.assertNotIn("data:image", text)
        self.assertEqual(by_id["team-quiz-night"]["media_js"], "template-media/team-quiz-night.js")
        made = make_editor_files.build()
        js = made[os.path.join(HUB, "web", "editor", "template-media", "team-quiz-night.js")].decode("utf-8")
        self.assertNotIn(b"\n", js.encode("utf-8"))                            # one line: git can't change its bytes
        prefix = '(window.GSB_TEMPLATE_MEDIA = window.GSB_TEMPLATE_MEDIA || {})["team-quiz-night"] = '
        media = json.loads(js[js.index(prefix) + len(prefix):].rstrip(";"))
        import base64
        url = media["media/lighthouse.jpg"]
        self.assertTrue(url.startswith("data:image/jpeg;base64,"))
        self.assertEqual(base64.b64decode(url.split(",", 1)[1]), raw)
        self.assertNotIn("media_js", by_id["mixed-quiz"])                       # no pictures, no media file

    def test_missing_template_picture_is_caught(self):
        tmp = TempDir("gsb_tpl_media_")
        try:
            with self.assertRaises(SystemExit):
                make_editor_files.template_media(tmp.path, {"rounds": [{"questions": [
                    {"type": "picture_reveal", "picture": "media/nope.jpg"}]}]})
        finally:
            tmp.cleanup()


@unittest.skipUnless(find_browser(), "needs Edge or Chrome (Windows PC)")
class EditorJsTest(unittest.TestCase):
    def test_sheet_and_zip_code(self):
        tmp = TempDir("gsb_editor_js_")
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_js_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            for budget in (5000, 15000, 30000):             # busy PC: the self-test may still say "running"
                dom = sh.dump("/editor/test.html", budget=budget)
                m = re.search(r'<pre id="result">(.*?)</pre>', dom, re.S)
                if m and m.group(1).strip() not in ("", "running"):
                    break
            if not dom.strip() and sys.platform.startswith("linux"):
                # the browser itself didn't start (no page at all): a CI machine problem, not an editor bug
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertIsNotNone(m, dom[:500] + "\n--- browser stderr ---\n" + sh.last_err)
            self.assertNotEqual(m.group(1).strip(), "running", "the editor self-test never finished")
            res = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
            self.assertEqual(res["fails"], [])
            self.assertGreaterEqual(res["passed"], 50)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


    def test_round_rules_panel(self):
        import copy
        from helpers import SAMPLE_QUIZ
        from gsb_hub import quiz as quiz_mod
        tmp = TempDir("gsb_editor_rounds_")
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["rounds"][0]["settings"] = {"wrong_answer": "steal_next", "buzz_points": 2000}
        quiz_mod.save(os.path.join(tmp.path, "quizzes", "round-rules"), q)
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_rounds_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            base = "/editor/?test=1&open=round-rules&sel="
            dom = sh.dump(base + "0,-1", budget=8000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertIn("Rules for this round (2 changed)", dom)
            self.assertEqual(dom.count("back to the quiz setting"), 2)
            self.assertRegex(dom, r'<select data-set="wrong_answer" data-r="0">.*?<option value="steal_next" selected'.replace(" selected", "[^>]*selected"))
            self.assertNotIn('data-set="theme"', dom)           # quiz-wide settings are not offered per round
            dom = sh.dump(base + "0,0", budget=8000)
            self.assertIn("Empty = quiz setting (2000)", dom)
            dom = sh.dump(base + "1,0", budget=8000)
            self.assertNotIn("Empty = quiz setting (2000)", dom)
            dom = sh.dump(base + "settings", budget=8000)
            self.assertIn('data-set="steal_points_pct"', dom)
            self.assertIn('data-set="theme"', dom)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


    def test_number_and_picture_reveal_questions(self):
        import copy
        from helpers import SAMPLE_QUIZ
        from gsb_hub import quiz as quiz_mod
        tmp = TempDir("gsb_editor_newmodes_")
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["rounds"][0]["questions"] = [
            {"id": "n1", "type": "number", "text": "How many?", "answer": 500,
             "ranges": [{"from": None, "to": 10}, {"from": 11, "to": 20}]},
            {"id": "p1", "type": "picture_reveal", "text": "Who is this?", "answer": "Me"},
            {"id": "n2", "type": "number", "text": "How tall?", "answer": 146, "ranges": []},
            {"id": "n3", "type": "number", "text": "Year?", "answer": 1969,
             "ranges": [{"from": None, "to": 1959}, {"from": 1960, "to": 1969}, {"from": 1970, "to": None}]},
        ]
        folder = os.path.join(tmp.path, "quizzes", "new-modes")
        quiz_mod.save(folder, q)
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_newmodes_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            base = "/editor/?test=1&open=new-modes&sel="
            dom = sh.dump(base + "0,3", budget=8000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertNotIn("data-js-error", dom)
            self.assertIn('class="tile on" data-act="kind" data-v="number"', dom)
            self.assertEqual(dom.count('data-bind="rfrom"'), 3)
            self.assertRegex(dom, r'(?s)optrow rangerow right">.{0,300}?value="1960"')      # B holds 1969
            for text in ("Round 1, question 1: the right number 500 is in none of the ranges",
                         "Round 1, question 2: add the picture to reveal",
                         "Round 1, question 3: fill in the A-D ranges"):
                self.assertIn(text, dom.replace("&quot;", '"'))
            dom = sh.dump(base + "0,1", budget=8000)
            self.assertIn('class="tile on" data-act="kind" data-v="picture_reveal"', dom)
            self.assertIn("It starts hard to see and gets clearer every 3 s (8 steps)", dom)
            # "Make ranges" fills 4 ranges around the answer and the editor saves them
            dom = sh.dump(base + "0,2&act=click:[data-act=mkranges];save:1", budget=10000)
            self.assertNotIn("data-js-error", dom)
            with open(os.path.join(folder, "quiz.json"), encoding="utf-8") as f:
                saved = json.load(f)
            rs = saved["rounds"][0]["questions"][2]["ranges"]
            self.assertEqual(len(rs), 4)
            self.assertIsNone(rs[0]["from"])
            self.assertIsNone(rs[3]["to"])
            norm, errors, _ = quiz_mod.normalize(dict(saved, rounds=[dict(saved["rounds"][0], questions=[saved["rounds"][0]["questions"][2]])]))
            self.assertEqual(errors, [])                      # the hub accepts what the editor made
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)

    def test_round_kinds_speed_and_final_wager(self):
        import copy
        from helpers import SAMPLE_QUIZ
        from gsb_hub import quiz as quiz_mod
        tmp = TempDir("gsb_editor_kinds_")
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["rounds"][0]["settings"] = {"round_kind": "speed", "speed_question_s": 9}
        q["rounds"][1]["settings"] = {"round_kind": "wager"}
        folder = os.path.join(tmp.path, "quizzes", "kinds")
        quiz_mod.save(folder, q)
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_kinds_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            base = "/editor/?test=1&open=kinds&sel="
            dom = sh.dump(base + "1,-1", budget=8000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertNotIn("data-js-error", dom)
            self.assertRegex(dom, r'<select data-set="round_kind" data-r="1">.*?<option value="wager"[^>]*selected')
            self.assertIn('data-set="wager_steps" data-r="1"', dom)
            self.assertNotIn('data-set="speed_round_s"', dom)               # only the rules of this kind
            dom = sh.dump(base + "0,0", budget=8000)
            self.assertIn("Speed round: every question has 9 s", dom)
            self.assertNotIn('data-bind="points"', dom)
            dom = sh.dump(base + "settings", budget=8000)
            self.assertNotIn('data-set="round_kind"', dom)                  # set per round, not for the quiz
            self.assertNotIn('data-set="wager_steps"', dom)
            # a wager question: the category field and the "Bets" preview stage; typing a category saves it
            dom = sh.dump(base + "1,0&stage=bets&act=fill:[data-bind=category]=Animals;save:1", budget=10000)
            self.assertNotIn("data-js-error", dom)
            self.assertIn('data-act="stage" data-v="bets"', dom)
            with open(os.path.join(folder, "quiz.json"), encoding="utf-8") as f:
                saved = json.load(f)
            self.assertEqual(saved["rounds"][1]["questions"][0]["category"], "Animals")
            self.assertEqual(saved["rounds"][1]["settings"], {"round_kind": "wager"})
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)

    def test_round_kinds_elimination_and_lightning(self):
        import copy
        from helpers import SAMPLE_QUIZ
        from gsb_hub import quiz as quiz_mod
        tmp = TempDir("gsb_editor_kinds5_")
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["rounds"][0]["settings"] = {"round_kind": "elimination", "lives": 4}
        q["rounds"][1]["settings"] = {"round_kind": "lightning", "lightning_time_s": 7}
        folder = os.path.join(tmp.path, "quizzes", "kinds5")
        quiz_mod.save(folder, q)
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_kinds5_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            base = "/editor/?test=1&open=kinds5&sel="
            dom = sh.dump(base + "0,-1", budget=8000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertNotIn("data-js-error", dom)
            self.assertRegex(dom, r'<select data-set="round_kind" data-r="0">.*?<option value="elimination"[^>]*selected')
            self.assertIn('data-set="lives" data-r="0"', dom)
            self.assertNotIn('data-set="lightning_time_s"', dom)
            self.assertIn("· elimination", dom.replace("&middot;", "·"))
            dom = sh.dump(base + "0,0&stage=winner", budget=8000)
            self.assertNotIn("data-js-error", dom)
            self.assertIn('data-v="winner"', dom)
            self.assertIn("Everyone starts with 4", dom)
            dom = sh.dump(base + "1,-1", budget=8000)
            self.assertIn('data-set="lightning_start_pot" data-r="1"', dom)
            dom = sh.dump(base + "1,0&stage=intro", budget=8000)
            self.assertNotIn("data-js-error", dom)
            self.assertIn('data-v="intro"', dom)
            self.assertIn("Lightning bonus: one player answers, 7 s per question", dom)
            self.assertNotIn('data-bind="points"', dom)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)
    def test_template_picture_and_spreadsheet_reach_the_hub(self):
        """A template with a picture makes a new quiz on the hub with its own copy of the picture; the spreadsheet
        template's new types and round kinds are saved as a quiz the hub accepts; offline (file://) the picture
        is loaded from template-media/<id>.js too."""
        from gsb_hub import quiz as quiz_mod
        tmp = TempDir("gsb_editor_tplpic_")
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_tplpic_profile_")
        root = os.path.join(tmp.path, "quizzes")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            dom = sh.dump("/editor/?test=1&act=click:[data-act=tpl][data-id=team-quiz-night]", budget=10000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertNotIn("data-js-error", dom)
            folder = os.path.join(root, "team-quiz-night")
            q = quiz_mod.load(folder)
            reveal = [x for r in q["rounds"] for x in r["questions"] if x["type"] == "picture_reveal"][0]
            with open(os.path.join(HUB, "quiz-templates", "team-quiz-night", "media", "lighthouse.jpg"), "rb") as f:
                want = f.read()
            with open(os.path.join(folder, *reveal["picture"].split("/")), "rb") as f:
                self.assertEqual(f.read(), want)
            # the spreadsheet template -> a new quiz on the hub
            dom = sh.dump("/editor/?test=1&csv=files/quiz-template.csv&act=click:[data-act=csv-new]", budget=10000)
            self.assertNotIn("data-js-error", dom)
            got = quiz_mod.load(os.path.join(root, "quiz-template"))           # raises if the hub finds errors
            self.assertEqual([r.get("settings", {}).get("round_kind", "normal") for r in got["rounds"]],
                             ["normal", "normal", "normal", "speed", "wager"])
            qs = [x for r in got["rounds"] for x in r["questions"]]
            self.assertEqual(len(qs), 11)
            self.assertEqual([x["type"] for x in qs if x["type"] in ("number", "picture_reveal")],
                             ["picture_reveal", "number", "number"])
            # offline: opened from a folder, the template's picture shows (loaded from template-media/<id>.js)
            offline = "file:///" + os.path.join(HUB, "web", "editor", "index.html").replace("\\", "/").replace("!", "%21") \
                + "?test=1&tpl=team-quiz-night&sel=0,3"
            dom = sh.dump(offline, budget=6000)
            self.assertNotIn("data-js-error", dom)
            self.assertIn('src="data:image/jpeg;base64,', dom)
            self.assertNotIn("is missing, add it again", dom)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

import json
import os
import unittest

from helpers import SAMPLE_QUIZ, TempDir, write_quiz

from gsb_hub import quiz as quiz_mod
from gsb_hub import settings as S


class SettingsTest(unittest.TestCase):
    def test_defaults_are_the_users_choices(self):
        d = S.defaults()
        self.assertEqual(d["wrong_answer"], "lock_out_player")
        self.assertEqual(d["wrong_penalty"], 0)
        self.assertTrue(d["answer_countdown"])
        self.assertEqual(d["answer_countdown_s"], 5)
        self.assertEqual(d["choice_answer_change"], "locked")
        self.assertEqual(d["choice_points"], "speed")
        self.assertEqual((d["choice_points_min"], d["choice_points_max"]), (500, 1000))
        self.assertEqual(d["theme"], "primetime")
        self.assertEqual(d["join_mode"], "press_to_join")
        self.assertEqual(d["buzz_points"], 1000)
        self.assertEqual(d["choice_time_s"], 20)
        self.assertEqual(d["truefalse_time_s"], 10)
        self.assertEqual((d["true_button"], d["false_button"]), ("A", "B"))
        self.assertEqual(d["buzz_opens"], "on_show")
        self.assertEqual(d["scoreboard_when"], "after_round")
        self.assertTrue(d["show_answer_split"])
        self.assertTrue(d["show_next_in_line"])
        self.assertEqual(d["choice_reveal"], "host")

    def test_every_default_passes_its_own_check(self):
        for s in S.SETTINGS:
            self.assertIsNone(S.check_value(s, s.default), s.key)

    def test_bad_values_fall_back_with_warning(self):
        out, w = S.resolve({"buzz_points": "lots", "wrong_answer": "explode", "answer_countdown_s": 999,
                            "volume": True, "future_rule": 1})
        self.assertEqual(out["buzz_points"], 1000)
        self.assertEqual(out["wrong_answer"], "lock_out_player")
        self.assertEqual(out["answer_countdown_s"], 5)
        self.assertEqual(out["volume"], 80)
        self.assertEqual(out["future_rule"], 1)
        self.assertEqual(len(w), 5)

    def test_cross_checks(self):
        out, w = S.resolve({"choice_points_min": 900, "choice_points_max": 100,
                            "true_button": "C", "false_button": "C"})
        self.assertEqual((out["choice_points_min"], out["choice_points_max"]), (100, 900))
        self.assertEqual((out["true_button"], out["false_button"]), ("A", "B"))
        self.assertEqual(len(w), 2)

    def test_only_changed_and_table(self):
        full, _ = S.resolve({"buzz_points": 500})
        self.assertEqual(S.only_changed(full), {"buzz_points": 500})
        keys = [t["key"] for t in S.table()]
        self.assertEqual(len(keys), len(set(keys)))
        json.dumps(S.table())


class QuizTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_is_valid(self):
        _, errors, warnings = quiz_mod.normalize(SAMPLE_QUIZ)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_errors_are_listed(self):
        bad = {"format": 1, "rounds": [{"questions": [
            {"id": "x", "type": "choice", "text": "Q", "options": ["one"], "correct": "C"},
            {"id": "x", "type": "nope", "text": ""},
            {"type": "truefalse", "text": "T", "correct": "yes"},
            {"type": "buzz", "text": "P", "picture": "../../etc/passwd"},
            {"type": "buzz", "text": "P", "points": -5},
        ]}]}
        _, errors, _ = quiz_mod.normalize(bad)
        text = " | ".join(errors)
        for part in ("fill in 2 to 4 answers", "pick the right answer (A)", "question 2: this question is damaged",
                     "add a question text", "pick the right answer (true or false)", "in the quiz's media folder",
                     "points must be"):
            self.assertIn(part, text)
        self.assertEqual(text.count("question 2: this question is damaged"), 2)   # id used twice + unknown type

    def test_newer_format_refused(self):
        _, errors, _ = quiz_mod.normalize({"format": 99, "rounds": []})
        self.assertTrue(any("newer" in e for e in errors))

    def test_save_load_roundtrip_keeps_unknown_fields(self):
        folder = write_quiz(self.tmp.path, buzz_points=700)
        with open(os.path.join(folder, "quiz.json"), encoding="utf-8") as f:
            raw = json.load(f)
        raw["rounds"][0]["questions"][0]["future_field"] = {"x": 1}
        raw["settings"]["volume"] = 80          # a default: not stored again
        quiz_mod.atomic_write_json(os.path.join(folder, "quiz.json"), raw)
        q = quiz_mod.load(folder)
        self.assertEqual(q["rounds"][0]["questions"][0]["future_field"], {"x": 1})
        quiz_mod.save(folder, q)
        with open(os.path.join(folder, "quiz.json"), encoding="utf-8") as f:
            again = json.load(f)
        self.assertEqual(again["settings"], {"buzz_points": 700})
        self.assertNotIn("_id", again)

    def test_list_quizzes_reports_broken_ones(self):
        write_quiz(self.tmp.path, "good")
        bad = os.path.join(self.tmp.path, "quizzes", "broken")
        os.makedirs(bad)
        with open(os.path.join(bad, "quiz.json"), "w", encoding="utf-8") as f:
            f.write("{not json")
        lst = {q["id"]: q for q in quiz_mod.list_quizzes(os.path.join(self.tmp.path, "quizzes"))}
        self.assertTrue(lst["good"]["ok"])
        self.assertEqual(lst["good"]["questions"], 4)
        self.assertFalse(lst["broken"]["ok"])


if __name__ == "__main__":
    unittest.main()

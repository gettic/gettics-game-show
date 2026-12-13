"""Round rules (a round can change quiz settings) and steal points. Test data only."""
import copy
import os
import unittest

from helpers import SAMPLE_QUIZ, TempDir, make_game, press, scores

from gsb_hub import quiz as quiz_mod
from gsb_hub import settings as settings_mod


def quiz_with(round_rules=None, **settings):
    q = copy.deepcopy(SAMPLE_QUIZ)
    q["rounds"][1]["questions"].append({"id": "b3", "type": "buzz", "text": "Buzz in round 2?", "answer": "Yes"})
    q["settings"] = dict(settings)
    for ri, rules in (round_rules or {}).items():
        q["rounds"][ri]["settings"] = rules
    norm, errors, warnings = quiz_mod.normalize(q)
    assert not errors, errors
    norm["_id"] = "test-quiz"
    return norm, warnings


def game_with(players=3, round_rules=None, **settings):
    g, clock = make_game(players)
    quiz, _ = quiz_with(round_rules, **settings)
    g.load_quiz(quiz)
    g.handle("start")
    g.take_outbox()
    return g, clock


def buzz(g, clock, *pids):
    for i, pid in enumerate(pids):
        press(g, pid, t_us=1000 + i * 100_000)
    clock.advance(0.05)
    g.tick()


class RoundRulesTest(unittest.TestCase):
    def test_round_rules_override_the_quiz_for_that_round_only(self):
        g, clock = game_with(2, {0: {"buzz_points": 2000}, 1: {"choice_time_s": 7}}, buzz_points=300)
        self.assertEqual(g.snapshot("show")["question"]["points"], 2000)
        self.assertEqual(g.active_settings()["buzz_points"], 2000)
        self.assertNotIn("settings", g.snapshot("host"))      # no page reads them: not sent with every change
        buzz(g, clock, 1)
        g.handle("judge_right")
        self.assertEqual(scores(g)[1], 2000)
        g.handle("next")                                      # b2, still round 1
        g.handle("next") if g.phase == "scores" else None
        g.handle("skip")
        g.handle("next")
        if g.phase == "scores":
            g.handle("next")
        self.assertEqual(g.question()["id"], "c1")            # round 2: quiz points again, its own timer
        self.assertEqual(g.active_settings()["buzz_points"], 300)
        self.assertEqual(g.snapshot("show")["mode"]["time_total_ms"], 7000)

    def test_bad_and_quiz_wide_round_rules_are_dropped_with_a_note(self):
        quiz, warnings = quiz_with({0: {"theme": "arcade", "buzz_points": -5, "nonsense": 1, "wrong_penalty": 50},
                                    1: "broken"})
        self.assertEqual(quiz["rounds"][0]["settings"], {"wrong_penalty": 50})
        self.assertNotIn("settings", quiz["rounds"][1])
        text = " ".join(warnings)
        for part in ("Round 1: Look is set for the whole quiz", "Round 1: A setting this version doesn't know was skipped", "Round 2: its rules can't be read"):
            self.assertIn(part, text)

    def test_round_rules_survive_save_and_load(self):
        tmp = TempDir()
        try:
            q = copy.deepcopy(SAMPLE_QUIZ)
            q["rounds"][1]["settings"] = {"wrong_answer": "steal_next", "steal_points_pct": 75}
            folder = os.path.join(tmp.path, "quizzes", "round-rules")
            quiz_mod.save(folder, q)
            back = quiz_mod.load(folder)
            self.assertEqual(back["rounds"][1]["settings"], {"wrong_answer": "steal_next", "steal_points_pct": 75})
            self.assertNotIn("settings", back["rounds"][0])
        finally:
            tmp.cleanup()

    def test_settings_table_marks_quiz_wide_settings(self):
        quiz_only = {s["key"] for s in settings_mod.table() if s["quiz_only"]}
        self.assertEqual(quiz_only, {"theme", "join_mode", "sounds", "volume",
                                     "teams", "team_pick", "team_names", "team_colors"})
        merged, keep, w = settings_mod.resolve_round(settings_mod.defaults(), {"true_button": "B"})
        self.assertEqual((merged["true_button"], merged["false_button"]), ("A", "B"))   # clash -> quiz buttons
        self.assertTrue(w)


class StealTest(unittest.TestCase):
    def test_next_in_line_steals_for_a_part_of_the_points(self):
        g, clock = game_with(3, wrong_answer="steal_next")
        buzz(g, clock, 1, 2, 3)
        self.assertEqual(g.mode.winner, 1)
        g.take_outbox()
        g.handle("judge_wrong")
        m = g.snapshot("show")["mode"]
        self.assertEqual((m["state"], m["winner"]), ("buzzed", 2))
        self.assertEqual(m["steal"], {"on": True, "tries_left": 1, "points": 500})
        self.assertEqual(m["countdown_total_ms"], 5000)
        self.assertEqual([e["player"] for e in m["queue"]], [3])
        out = g.take_outbox()
        self.assertTrue(any(c["cmd"] == "led" and c["to"] == [2] for c in out))      # the stealer's dome blinks
        self.assertFalse(any(c["cmd"] == "arm" for c in out))                         # no new buzzing round
        g.handle("judge_right")
        self.assertEqual(scores(g), {1: 0, 2: 500, 3: 0})
        self.assertEqual(g.snapshot("show")["mode"]["attempts"],
                         [{"player": 1, "right": False}, {"player": 2, "right": True, "steal": True}])

    def test_nobody_in_line_opens_the_buzzers_for_a_steal(self):
        g, clock = game_with(3, wrong_answer="steal_next", steal_wrong_penalty=100, wrong_penalty=200)
        buzz(g, clock, 1)
        g.take_outbox()
        g.handle("judge_wrong")
        m = g.snapshot("show")["mode"]
        self.assertEqual(m["state"], "open")
        self.assertTrue(m["steal"]["on"])                 # the next one to buzz steals
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], [2, 3])
        buzz(g, clock, 3)
        self.assertTrue(g.snapshot("show")["mode"]["steal"]["on"])
        g.handle("judge_wrong")                 # one steal try (default) -> question over
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(scores(g), {1: -200, 2: 0, 3: -100})

    def test_more_steal_tries_and_points_from_the_question(self):
        g, clock = game_with(4, wrong_answer="steal_next", steal_tries=2, steal_points_pct=25)
        g.question()["points"] = 400
        buzz(g, clock, 1, 2, 3, 4)
        g.handle("judge_wrong")
        self.assertEqual(g.mode.winner, 2)
        g.handle("judge_wrong")
        m = g.snapshot("host")["mode"]
        self.assertEqual((m["winner"], m["steal"]["tries_left"], m["steal"]["points"]), (3, 1, 100))
        g.handle("judge_wrong")
        self.assertEqual(g.phase, "reveal")    # 4 never gets a turn: 2 tries used
        self.assertEqual(g.mode.locked_out, [1, 2, 3])

    def test_steal_countdown_runs_out(self):
        g, clock = game_with(3, wrong_answer="steal_next", steal_countdown_s=3, answer_countdown_s=10)
        buzz(g, clock, 1, 2)
        self.assertEqual(g.snapshot("show")["mode"]["countdown_total_ms"], 10000)
        g.handle("judge_wrong")
        self.assertEqual(g.snapshot("show")["mode"]["countdown_total_ms"], 3000)
        clock.advance(3.1)
        g.tick()
        self.assertEqual(g.phase, "reveal")    # ran out = wrong steal, no tries left
        self.assertEqual(g.mode.attempts[-1], {"player": 2, "right": False, "steal": True})

    def test_no_steal_countdown_and_host_decides(self):
        g, clock = game_with(3, wrong_answer="steal_next", steal_countdown_s=0)
        buzz(g, clock, 1, 2)
        g.handle("judge_wrong")
        m = g.snapshot("show")["mode"]
        self.assertIsNone(m["countdown_ms"])
        self.assertIsNone(m["countdown_total_ms"])
        clock.advance(60)
        g.tick()
        self.assertEqual(g.mode.state, "buzzed")

    def test_steal_only_in_the_round_that_asks_for_it(self):
        g, clock = game_with(3, {0: {"wrong_answer": "steal_next"}})
        buzz(g, clock, 1, 2)
        g.handle("judge_wrong")
        self.assertTrue(g.mode.stealing)
        g.handle("judge_right")
        while g.question()["id"] != "b3":       # on to the buzz question of round 2 (quiz rules)
            g.handle("skip") if g.phase == "question" else g.handle("next")
        buzz(g, clock, 1, 2)
        g.handle("judge_wrong")
        self.assertFalse(g.mode.stealing)
        self.assertEqual(g.mode.state, "open")

    def test_default_is_unchanged(self):
        g, clock = game_with(3)
        buzz(g, clock, 1, 2)
        g.handle("judge_wrong")
        self.assertEqual(g.mode.state, "open")
        self.assertIsNone(g.snapshot("show")["mode"]["steal"])


if __name__ == "__main__":
    unittest.main()

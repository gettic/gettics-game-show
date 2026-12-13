"""Closest number (A-D ranges) and picture reveal. Test data only."""
import copy
import unittest

from helpers import SAMPLE_QUIZ, make_game, press, scores

from gsb_hub import numranges
from gsb_hub import quiz as quiz_mod

RANGES = [{"from": None, "to": 49}, {"from": 50, "to": 99}, {"from": 100, "to": 139}, {"from": 140, "to": None}]
NUMBER_Q = {"id": "n1", "type": "number", "text": "How many?", "answer": 146, "ranges": RANGES}
REVEAL_Q = {"id": "p1", "type": "picture_reveal", "text": "Which city?", "picture": "media/city.jpg",
            "answer": "Paris"}


def norm(questions, **settings):
    q = copy.deepcopy(SAMPLE_QUIZ)
    q["settings"] = dict(settings)
    q["rounds"] = [{"title": "New modes", "questions": copy.deepcopy(questions)}]
    n, errors, warnings = quiz_mod.normalize(q)
    return n, errors


def game(questions, players=3, **settings):
    g, clock = make_game(players)
    quiz, errors = norm(questions, **settings)
    assert not errors, errors
    quiz["_id"] = "test-quiz"
    g.load_quiz(quiz)
    g.handle("start")
    g.take_outbox()
    return g, clock


class RangesTest(unittest.TestCase):
    def test_labels(self):
        self.assertEqual([numranges.label(r) for r in RANGES], ["49 or less", "50 – 99", "100 – 139", "140 or more"])
        self.assertEqual(numranges.label({"from": 12000, "to": 12000}), "12 000")
        self.assertEqual(numranges.fmt(3.5), "3.5")

    def test_checks(self):
        self.assertIsNone(numranges.problem(RANGES))
        self.assertTrue(numranges.problem(RANGES[:1]))                                   # 1 range
        self.assertTrue(numranges.problem([{"from": 1, "to": 10}, {"from": 10, "to": 20}]))   # overlap
        self.assertTrue(numranges.problem([{"from": 1, "to": 10}, {"from": None, "to": 20}]))  # open start not first
        self.assertTrue(numranges.problem([{"from": 9, "to": 1}, {"from": 10, "to": 20}]))     # high to low
        self.assertTrue(numranges.problem([{"from": "a", "to": 1}, {"from": 10, "to": 20}]))
        self.assertEqual(numranges.index_of(RANGES, 146), 3)
        self.assertEqual(numranges.index_of(RANGES, -5), 0)
        self.assertIsNone(numranges.index_of([{"from": 1, "to": 5}, {"from": 7, "to": 9}], 6))

    def test_made_ranges_hold_the_answer_in_different_places(self):
        places = set()
        for qid in ("q1", "q2", "q3", "q4", "q5", "q6", "n1", "abc"):
            for ans in (146, 7, 0, 1969, 3.7, 8849, -40):
                rs = numranges.make(ans, 4, qid)
                self.assertIsNone(numranges.problem(rs), (ans, rs))
                i = numranges.index_of(rs, ans)
                self.assertIsNotNone(i, (ans, rs))
                places.add(i)
        self.assertEqual(places, {0, 1, 2, 3})
        self.assertEqual(numranges.make(146, 4, "q1"), numranges.make(146, 4, "q1"))      # same every time


class NumberQuizFileTest(unittest.TestCase):
    def test_good_question(self):
        _, errors = norm([NUMBER_Q])
        self.assertEqual(errors, [])

    def test_problems(self):
        bad = [dict(NUMBER_Q, answer="many"), dict(NUMBER_Q, ranges=[]), dict(NUMBER_Q, answer=45.5,
               ranges=[{"from": 1, "to": 45}, {"from": 46, "to": 90}]), dict(NUMBER_Q, ranges=RANGES[::-1])]
        for i, q in enumerate(bad):
            q["id"] = f"x{i}"
        _, errors = norm(bad)
        text = " | ".join(errors)
        for part in ("type the right number", "fill in the A-D ranges", "45.5 is in none of the ranges",
                     "only the first range may leave \"from\" empty"):
            self.assertIn(part, text)

    def test_no_ranges_is_fine_with_auto_ranges(self):
        q = dict(NUMBER_Q)
        del q["ranges"]
        _, errors = norm([q], number_auto_ranges=True)
        self.assertEqual(errors, [])
        rq = copy.deepcopy(SAMPLE_QUIZ)
        rq["rounds"] = [{"title": "R", "settings": {"number_auto_ranges": True}, "questions": [q]}]
        self.assertEqual(quiz_mod.normalize(rq)[1], [])                   # a round's own rule counts too


class NumberModeTest(unittest.TestCase):
    def test_right_range_full_points_neighbour_part(self):
        g, clock = game([NUMBER_Q], 4, choice_points="fixed", number_points="fixed", number_near_points_pct=50,
                        choice_wrong_penalty=100)
        s = g.snapshot("show")
        self.assertEqual(s["question"]["options"], ["49 or less", "50 – 99", "100 – 139", "140 or more"])
        self.assertNotIn("correct", s["question"])                          # secret until the reveal
        h = g.snapshot("host")["question"]
        self.assertEqual((h["correct"], h["answer"], h["near"]), ("D", "146", ["C"]))
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"]
        press(g, 1, "D", t_us=100)
        press(g, 2, "C", t_us=200)
        press(g, 3, "B", t_us=300)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 1000, 2: 500, 3: -100, 4: 0})
        m = g.snapshot("show")["mode"]
        self.assertEqual((m["type"], m["near"], m["near_pct"]), ("number", ["C"], 50))
        self.assertEqual(m["results"]["2"], {"btn": "C", "right": False, "near": True, "points": 500, "ms": 0})
        q = g.snapshot("show")["question"]
        self.assertEqual((q["correct"], q["answer"]), ("D", "146"))
        self.assertEqual(g.score_log[1]["reason"], "number near")
        out = g.take_outbox()
        self.assertTrue(any(c["cmd"] == "reveal" and c["correct"] == "D" for c in out))

    def test_speed_points_and_no_near(self):
        g, clock = game([NUMBER_Q], 2, number_near_points_pct=0, choice_points_max=1000, choice_points_min=500,
                        choice_time_s=10)
        clock.advance(5)
        press(g, 1, "D", t_us=5_000_000)
        press(g, 2, "C", t_us=5_000_000)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 750, 2: 0})
        self.assertEqual(g.snapshot("show")["mode"]["near"], [])

    def test_only_buttons_of_the_ranges_are_armed(self):
        q = dict(NUMBER_Q, ranges=[{"from": 0, "to": 99}, {"from": 100, "to": 199}])
        g, clock = make_game(2)
        quiz, errors = norm([q])
        quiz["_id"] = "t"
        g.load_quiz(quiz)
        g.handle("start")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual([x["i"] for x in arm["leds"]], ["A", "B"])
        press(g, 1, "C", t_us=10)                    # not a range: ignored
        self.assertEqual(g.snapshot("show")["mode"]["answered_count"], 0)

    def test_auto_ranges_when_none_given(self):
        q = dict(NUMBER_Q)
        del q["ranges"]
        g, clock = game([q], 2, number_auto_ranges=True)
        opts = g.snapshot("show")["question"]["options"]
        self.assertEqual(len(opts), 4)
        self.assertEqual(opts, [numranges.label(r) for r in numranges.make(146, 4, "n1")])
        self.assertIn(g.snapshot("host")["question"]["correct"], "ABCD")


class PictureRevealTest(unittest.TestCase):
    def setUp(self):
        self.g, self.clock = game([REVEAL_Q, dict(REVEAL_Q, id="p2")], 3, reveal_steps=5, reveal_step_s=2,
                                  reveal_points_max=1000, reveal_points_min=200, answer_countdown_s=10)

    def rv(self):
        return self.g.snapshot("show")["mode"]["reveal"]

    def test_quiz_file_needs_a_picture(self):
        _, errors = norm([dict(REVEAL_Q, picture=None)])
        self.assertIn("add the picture to reveal", " ".join(errors))

    def test_steps_and_points_fall_while_open(self):
        g, clock = self.g, self.clock
        r = self.rv()
        self.assertEqual((r["step"], r["steps"], r["points_now"], r["style"], r["running"]), (1, 5, 1000, "pixels", True))
        self.assertEqual(g.snapshot("show")["mode"]["type"], "picture_reveal")
        v = g.version
        clock.advance(4.1)
        g.tick()
        self.assertGreater(g.version, v)                     # a new step is sent to the screens
        self.assertEqual((self.rv()["step"], self.rv()["points_now"]), (3, 600))
        self.assertEqual(g.snapshot("show")["question"]["points"], 600)
        clock.advance(60)
        g.tick()
        self.assertEqual((self.rv()["step"], self.rv()["points_now"]), (5, 200))     # stays at the last step

    def test_buzz_freezes_the_picture_and_scores_that_step(self):
        g, clock = self.g, self.clock
        clock.advance(2.5)                                    # step 2 = 800
        g.tick()
        press(g, 1, t_us=2_400_000)
        clock.advance(0.05)
        g.tick()
        self.assertEqual(g.mode.state, "buzzed")
        clock.advance(8)                                      # answering: the picture doesn't change
        g.tick()
        self.assertEqual((self.rv()["step"], self.rv()["running"]), (2, False))
        g.handle("judge_right")
        self.assertEqual(scores(g)[1], 800)
        self.assertEqual(g.snapshot("show")["question"]["points"], 800)       # the reveal line shows what was won

    def test_wrong_answer_keeps_sharpening_for_the_others(self):
        g, clock = self.g, self.clock
        press(g, 1, t_us=100_000)
        clock.advance(0.05)
        g.tick()
        clock.advance(5)
        g.tick()
        g.handle("judge_wrong")
        self.assertEqual((g.mode.state, self.rv()["step"], self.rv()["running"]), ("open", 1, True))
        clock.advance(2.1)
        g.tick()
        self.assertEqual(self.rv()["step"], 2)
        press(g, 2, t_us=int((clock.t - g.mode.armed_at) * 1e6))
        clock.advance(0.05)
        g.tick()
        g.handle("judge_right")
        self.assertEqual(scores(g), {1: 0, 2: 800, 3: 0})

    def test_picture_can_stop_after_a_wrong_answer(self):
        g, clock = game([REVEAL_Q], 3, reveal_keeps_going=False, reveal_steps=5, reveal_step_s=2)
        clock.advance(2.1)
        g.tick()
        press(g, 1, t_us=2_100_000)
        clock.advance(0.05)
        g.tick()
        g.handle("judge_wrong")
        clock.advance(30)
        g.tick()
        r = g.snapshot("show")["mode"]["reveal"]
        self.assertEqual((r["step"], r["running"]), (2, False))

    def test_pause_stops_the_clock(self):
        g, clock = self.g, self.clock
        clock.advance(1)
        g.handle("pause")
        clock.advance(30)
        g.tick()
        self.assertEqual(self.rv()["step"], 1)
        g.handle("resume")
        clock.advance(0.5)
        g.tick()
        self.assertEqual(self.rv()["step"], 1)
        clock.advance(0.6)
        g.tick()
        self.assertEqual(self.rv()["step"], 2)

    def test_question_points_and_steal(self):
        g, clock = game([dict(REVEAL_Q, points=500)], 3, wrong_answer="steal_next", steal_points_pct=50,
                        reveal_steps=5, reveal_step_s=2, reveal_points_max=1000, reveal_points_min=200)
        self.assertEqual((self_rv := g.snapshot("show")["mode"]["reveal"])["points_max"], 500)
        self.assertEqual(self_rv["points_min"], 100)
        clock.advance(2.1)                               # step 2: 500 - 100 = 400
        press(g, 1, t_us=2_100_000)
        press(g, 2, t_us=2_200_000)
        clock.advance(0.05)
        g.tick()
        g.handle("judge_wrong")
        m = g.snapshot("show")["mode"]
        self.assertEqual((m["winner"], m["steal"]["points"]), (2, 200))
        g.handle("judge_right")
        self.assertEqual(scores(g)[2], 200)


if __name__ == "__main__":
    unittest.main()

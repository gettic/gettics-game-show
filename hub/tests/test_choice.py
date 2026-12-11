import unittest

from helpers import make_game, press, scores


def to_choice(g):
    g.handle("goto", {"round": 1, "question": 0})
    g.take_outbox()


class ChoiceTest(unittest.TestCase):
    def test_arm_carries_theme_led_colors(self):
        g, _ = make_game(2)
        g.handle("goto", {"round": 1, "question": 0})
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][0]
        self.assertEqual(arm["mode"], "choice")
        self.assertEqual([l["i"] for l in arm["leds"]], ["A", "B", "C", "D"])     # names (PROTOCOL.md A4.2)

    def test_speed_points(self):
        g, clock = make_game(3, end_when_all_answered=False)
        to_choice(g)
        press(g, 1, "A", t_us=0)                 # instant, right -> 1000
        press(g, 2, "A", t_us=10_000_000)        # half of 20 s, right -> 750
        press(g, 3, "B", t_us=1_000_000)         # wrong -> 0
        clock.advance(20.01); g.tick()
        self.assertEqual(g.mode.state, "closed")
        g.handle("next")                         # reveal
        self.assertEqual(scores(g), {1: 1000, 2: 750, 3: 0})
        snap = g.snapshot("show")["mode"]
        self.assertEqual(snap["split"], {"A": 2, "B": 1, "C": 0, "D": 0})
        reveal = [c for c in g.take_outbox() if c["cmd"] == "reveal"][0]
        self.assertEqual(reveal["correct"], "A")
        self.assertEqual(reveal["picks"], {"1": "A", "2": "A", "3": "B"})

    def test_fixed_points_and_wrong_penalty(self):
        g, clock = make_game(2, choice_points="fixed", choice_fixed_points=400, choice_wrong_penalty=100)
        to_choice(g)
        press(g, 1, "A", t_us=19_000_000)
        press(g, 2, "C", t_us=1)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 400, 2: -100})

    def test_locked_first_press_counts(self):
        g, clock = make_game(2, end_when_all_answered=False)
        to_choice(g)
        press(g, 1, "B", t_us=1_000_000)
        press(g, 1, "A", t_us=2_000_000)
        g.handle("reveal")
        self.assertEqual(g.mode.results[1]["btn"], "B")

    def test_changeable_last_press_counts_and_time_is_the_last(self):
        g, clock = make_game(2, end_when_all_answered=False, choice_answer_change="changeable")
        to_choice(g)
        press(g, 1, "B", t_us=1_000_000)
        press(g, 1, "A", t_us=10_000_000)
        g.handle("reveal")
        self.assertEqual(g.mode.results[1], {"btn": "A", "right": True, "points": 750, "ms": 10000})

    def test_ends_early_when_everyone_answered(self):
        g, clock = make_game(2)
        to_choice(g)
        press(g, 1, "A", t_us=1)
        self.assertEqual(g.mode.state, "open")
        press(g, 2, "D", t_us=2)
        self.assertEqual(g.mode.state, "closed")

    def test_host_reveals_by_default(self):
        g, clock = make_game(1)
        to_choice(g)
        clock.advance(20.01); g.tick()
        self.assertEqual((g.phase, g.mode.state), ("question", "closed"))

    def test_auto_reveal_setting(self):
        g, clock = make_game(1, choice_reveal="auto")
        to_choice(g)
        press(g, 1, "A", t_us=0)                 # everyone answered -> closes -> reveals at once
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(scores(g), {1: 1000})

    def test_dome_and_unknown_buttons_ignored(self):
        g, _ = make_game(1, end_when_all_answered=False)
        to_choice(g)
        press(g, 1, "dome", t_us=1)
        press(g, 1, "Z", t_us=1)
        self.assertEqual(g.mode.answers, {})

    def test_show_hides_picks_until_reveal(self):
        g, _ = make_game(2, end_when_all_answered=False)
        to_choice(g)
        press(g, 1, "C", t_us=1)
        show = g.snapshot("show")["mode"]
        self.assertEqual(show["answered"], [1])
        self.assertEqual(show["answered_count"], 1)
        self.assertNotIn("picks", show)
        self.assertEqual(g.snapshot("host")["mode"]["picks"], {"1": "C"})

    def test_answer_split_off(self):
        g, _ = make_game(1, show_answer_split=False)
        to_choice(g)
        press(g, 1, "A", t_us=1)
        g.handle("reveal")
        self.assertNotIn("split", g.snapshot("show")["mode"])
        self.assertIn("split", g.snapshot("host")["mode"])

    def test_true_false_buttons(self):
        g, clock = make_game(2, end_when_all_answered=False)
        g.handle("goto", {"round": 1, "question": 1})     # correct = False -> button B (default)
        press(g, 1, "B", t_us=0)
        press(g, 2, "A", t_us=0)
        press(g, 2, "C", t_us=0)                          # not a true/false button
        self.assertEqual(g.mode.time_s(), 10)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 1000, 2: 0})

    def test_true_false_custom_buttons(self):
        g, _ = make_game(1, true_button="C", false_button="D")
        g.handle("goto", {"round": 1, "question": 1})
        press(g, 1, "D", t_us=0)
        g.handle("reveal")
        self.assertTrue(g.mode.results[1]["right"])

    def test_pause_freezes_timer_and_ignores_presses(self):
        g, clock = make_game(2, end_when_all_answered=False)
        to_choice(g)
        clock.advance(5)
        g.handle("pause")
        self.assertTrue(any(c["cmd"] == "lock" for c in g.take_outbox()))
        clock.advance(100); g.tick()
        self.assertEqual(g.mode.state, "open")
        self.assertEqual(g.snapshot("show")["mode"]["time_left_ms"], 15000)
        press(g, 1, "A", t_us=1)
        self.assertEqual(g.mode.answers, {})
        g.handle("resume")
        rearm = [c for c in g.take_outbox() if c["cmd"] == "arm"]
        self.assertEqual(len(rearm), 1)
        # 5 s before the pause count; the 100 s pause does not
        press(g, 1, "A", t_us=5_000_000)
        g.handle("reveal")
        self.assertEqual(g.mode.results[1]["ms"], 10000)
        self.assertEqual(g.mode.results[1]["points"], 750)


if __name__ == "__main__":
    unittest.main()

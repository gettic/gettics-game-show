import unittest

from helpers import make_game, press, scores

from gsb_hub.commands import CommandError


class BuzzTest(unittest.TestCase):
    def test_lobby_join_and_start(self):
        g, _ = make_game(3)
        self.assertEqual(sorted(g.players), [1, 2, 3])
        self.assertEqual([p.name for p in g.players.values()], ["Player 1", "Player 2", "Player 3"])
        self.assertEqual(len({p.color for p in g.players.values()}), 3)
        g.handle("start")
        self.assertEqual(g.phase, "question")
        arms = [c for c in g.take_outbox() if c["cmd"] == "arm"]
        self.assertEqual(len(arms), 1)                     # buzzers open on show (default)
        self.assertEqual(arms[0]["mode"], "buzz")
        self.assertEqual(arms[0]["to"], [1, 2, 3])

    def test_fastest_press_time_wins_not_arrival_order(self):
        g, clock = make_game(3, start=True)
        press(g, 2, t_us=250_000)          # arrives first, pressed later
        press(g, 3, t_us=120_000)          # arrives second, pressed first
        self.assertEqual(g.mode.state, "deciding")
        clock.advance(0.031)
        g.tick()
        self.assertEqual(g.mode.state, "buzzed")
        self.assertEqual(g.mode.winner, 3)
        self.assertEqual(g.mode.queue, [{"player": 2, "gap_ms": 130}])
        out = g.take_outbox()
        self.assertTrue(any(c["cmd"] == "lock" for c in out))
        self.assertTrue(any(c["cmd"] == "led" and c["to"] == [3] for c in out))

    def test_right_answer_scores_and_reveals(self):
        g, clock = make_game(2, start=True)
        press(g, 1, t_us=1000)
        clock.advance(0.05); g.tick()
        g.handle("judge_right")
        self.assertEqual(scores(g), {1: 1000, 2: 0})
        self.assertEqual(g.phase, "reveal")
        snap = g.snapshot("show")
        self.assertEqual(snap["question"]["answer"], "Saturn")    # shown after the reveal
        self.assertNotIn("notes", snap["question"])

    def test_show_never_sees_answer_before_reveal(self):
        g, _ = make_game(2, start=True)
        show = g.snapshot("show")["question"]
        host = g.snapshot("host")["question"]
        self.assertNotIn("answer", show)
        self.assertNotIn("correct", show)
        self.assertEqual(host["answer"], "Saturn")
        self.assertEqual(host["notes"], "host only")

    def test_wrong_locks_player_out_and_reopens(self):
        g, clock = make_game(3, start=True)
        press(g, 1, t_us=1000)
        clock.advance(0.05); g.tick()
        g.handle("judge_wrong")
        self.assertEqual(g.mode.state, "open")
        self.assertEqual(g.mode.locked_out, [1])
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], [2, 3])
        press(g, 1, t_us=10)               # locked out: ignored
        self.assertEqual(g.mode.state, "open")
        press(g, 2, t_us=5000)
        clock.advance(0.05); g.tick()
        self.assertEqual(g.mode.winner, 2)
        g.handle("judge_wrong")
        press(g, 3, t_us=5000)
        clock.advance(0.05); g.tick()
        g.handle("judge_wrong")             # everyone wrong -> question over
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(scores(g), {1: 0, 2: 0, 3: 0})     # default: no penalty

    def test_penalty_and_end_question_policy(self):
        g, clock = make_game(2, start=True, wrong_penalty=250, wrong_answer="end_question")
        press(g, 2, t_us=1)
        clock.advance(0.05); g.tick()
        g.handle("judge_wrong")
        self.assertEqual(scores(g), {1: 0, 2: -250})
        self.assertEqual(g.phase, "reveal")

    def test_reopen_all_lets_the_same_player_buzz_again(self):
        g, clock = make_game(2, start=True, wrong_answer="reopen_all")
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        g.handle("judge_wrong")
        press(g, 1, t_us=2)
        clock.advance(0.05); g.tick()
        self.assertEqual(g.mode.winner, 1)

    def test_countdown_runs_out_counts_as_wrong(self):
        g, clock = make_game(2, start=True)
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        self.assertEqual(g.snapshot("show")["mode"]["countdown_ms"], 5000)
        clock.advance(5.01); g.tick()
        self.assertEqual(g.mode.locked_out, [1])
        self.assertEqual(g.mode.state, "open")

    def test_countdown_host_decides(self):
        g, clock = make_game(2, start=True, countdown_runs_out="host")
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        clock.advance(6); g.tick()
        self.assertEqual(g.mode.state, "buzzed")
        self.assertTrue(g.mode.time_up)
        g.handle("judge_right")
        self.assertEqual(scores(g)[1], 1000)

    def test_countdown_off(self):
        g, clock = make_game(2, start=True, answer_countdown=False)
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        clock.advance(60); g.tick()
        self.assertEqual(g.mode.state, "buzzed")
        self.assertIsNone(g.snapshot("show")["mode"]["countdown_ms"])

    def test_buzzers_open_on_host_command(self):
        g, clock = make_game(2, start=True, buzz_opens="host")
        self.assertEqual(g.mode.state, "waiting")
        press(g, 1, t_us=1, rnd=0)
        self.assertEqual(g.mode.state, "waiting")
        g.handle("open_buzzers")
        self.assertEqual(g.mode.state, "open")

    def test_buzz_time_limit(self):
        g, clock = make_game(2, start=True, buzz_time_limit_s=10)
        clock.advance(10.1); g.tick()
        self.assertEqual(g.phase, "reveal")

    def test_decision_window_zero_decides_at_once(self):
        g, _ = make_game(2, start=True, decision_window_ms=0)
        press(g, 2, t_us=5)
        self.assertEqual(g.mode.state, "buzzed")

    def test_next_in_line_hidden_on_show_when_off(self):
        g, clock = make_game(3, start=True, show_next_in_line=False)
        press(g, 1, t_us=1); press(g, 2, t_us=2)
        clock.advance(0.05); g.tick()
        self.assertEqual(g.snapshot("show")["mode"]["queue"], [])
        self.assertEqual(len(g.snapshot("host")["mode"]["queue"]), 1)

    def test_question_points_override(self):
        g, clock = make_game(1, start=True)
        g.quiz["rounds"][0]["questions"][0]["points"] = 300
        g.mode.q = g.quiz["rounds"][0]["questions"][0]
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        g.handle("judge_right")
        self.assertEqual(scores(g)[1], 300)

    def test_judge_without_buzz_is_refused(self):
        g, _ = make_game(2, start=True)
        with self.assertRaises(CommandError):
            g.handle("judge_right")

    def test_press_from_an_old_round_is_ignored(self):
        g, clock = make_game(2, start=True)
        old = g.mode.round_id
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        g.handle("judge_wrong")           # re-armed with a new round
        self.assertNotEqual(g.mode.round_id, old)
        press(g, 2, t_us=1, rnd=999)      # unknown round
        self.assertEqual(g.mode.state, "open")

    def test_late_earlier_press_keeps_winner_and_is_flagged(self):
        # the user's choice: the announced winner stays; the late one goes first in "next in line", flagged
        g, clock = make_game(3, start=True)
        press(g, 2, t_us=200_000)
        press(g, 3, t_us=300_000)
        clock.advance(0.05); g.tick()
        self.assertEqual((g.mode.state, g.mode.winner), ("buzzed", 2))
        g.take_outbox()
        press(g, 1, t_us=150_000)          # pressed 50 ms before the winner, arrived after the decision
        self.assertEqual(g.mode.winner, 2)
        self.assertEqual(g.mode.queue, [{"player": 1, "gap_ms": -50, "late": True, "earlier_ms": 50},
                                        {"player": 3, "gap_ms": 100}])
        self.assertFalse([c for c in g.take_outbox() if c["cmd"] == "led"])   # no new winner light
        snap = g.snapshot("host")["mode"]
        self.assertEqual((snap["winner"], snap["queue"][0]["late"]), (2, True))
        g.handle("judge_wrong")            # the late one may still buzz in the reopened round
        self.assertEqual(g.mode.state, "open")

    def test_winner_light_is_the_dome_by_name(self):
        g, clock = make_game(2, start=True)
        press(g, 1, t_us=1000)
        clock.advance(0.05); g.tick()
        led = [c for c in g.take_outbox() if c["cmd"] == "led"][0]
        self.assertEqual(led["leds"], [{"i": "dome", "c": g.players[1].color, "fx": "blink", "ms": 250}])


if __name__ == "__main__":
    unittest.main()

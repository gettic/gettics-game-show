"""Final wager rounds and speed rounds (game modes batch 4). Test data only."""
import copy
import unittest

from helpers import make_game, press, scores

from gsb_hub import quiz as quiz_mod
from gsb_hub import settings as settings_mod


def choice_q(qid, correct="B", **extra):
    return {"id": qid, "type": "choice", "text": f"Question {qid}?", "options": ["One", "Two", "Three", "Four"],
            "correct": correct, **extra}


def build(rounds, **settings):
    q = {"format": 1, "title": "Batch 4 test", "settings": dict(settings), "rounds": rounds}
    norm, errors, warnings = quiz_mod.normalize(copy.deepcopy(q))
    assert not errors, errors
    norm["_id"] = "batch4-test"
    return norm, warnings


def game(rounds, players=3, start=True, scores_at=None, **settings):
    g, clock = make_game(players)
    g.buzzer_timeout_s = 1e9                 # the fake clock jumps; the buzzers stay "connected"
    quiz, _ = build(rounds, **settings)
    g.load_quiz(quiz)
    for pid, sc in (scores_at or {}).items():
        g.players[pid].score = sc
    if start:
        g.handle("start")
    g.take_outbox()
    return g, clock


def wager_round(*questions, **rules):
    return {"title": "Final round", "settings": {"round_kind": "wager", **rules}, "questions": list(questions)}


class WagerTest(unittest.TestCase):
    def test_bet_then_answer_right_wins_wrong_and_silent_lose(self):
        g, clock = game([wager_round(choice_q("w1", category="Space"))], players=4,
                        scores_at={1: 1000, 2: 1000, 3: 800, 4: 500})
        show = g.snapshot("show")
        self.assertEqual(show["mode"]["wager"]["phase"], "betting")
        self.assertEqual(show["question"]["text"], "")                 # secret while betting
        self.assertIsNone(show["question"]["options"])
        self.assertEqual(show["question"]["category"], "Space")
        self.assertIsNone(show["question"]["points"])
        self.assertEqual(g.snapshot("host")["question"]["text"], "Question w1?")
        self.assertEqual(g.snapshot("host")["next"], "Show the question")
        press(g, 1, "D", t_us=1000)          # all in
        press(g, 2, "B", t_us=2000)          # 25 %
        press(g, 3, "C", t_us=3000)          # 50 %, then won't answer
        self.assertNotIn("stakes", g.snapshot("show")["mode"]["wager"])     # bets stay secret on the show
        self.assertEqual(g.snapshot("host")["mode"]["wager"]["stakes"]["2"]["points"], 250)
        clock.advance(21)
        g.tick()
        self.assertEqual(g.mode.state, "bets_closed")
        g.handle("next")                     # = Show the question
        self.assertEqual(g.mode.state, "open")
        self.assertEqual(g.snapshot("show")["question"]["text"], "Question w1?")
        press(g, 1, "B", t_us=1000)          # right
        press(g, 2, "A", t_us=1000)          # wrong
        press(g, 4, "B", t_us=1000)          # right, but didn't bet: 0
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 2000, 2: 750, 3: 400, 4: 500})
        res = g.snapshot("show")["mode"]["results"]
        self.assertEqual((res["1"]["points"], res["2"]["points"], res["3"]["points"]), (1000, -250, -400))
        self.assertIsNone(res["3"]["btn"])
        self.assertIn("stakes", g.snapshot("show")["mode"]["wager"])          # now the show may see them

    def test_bets_end_early_when_everyone_has_bet_and_bet_presses_are_not_answers(self):
        g, clock = game([wager_round(choice_q("w1"))], players=2, scores_at={1: 1000, 2: 1000})
        bet_round = g.mode.round_id
        press(g, 1, "A", t_us=1000)
        press(g, 2, "B", t_us=1000)
        self.assertEqual(g.mode.state, "bets_closed")
        g.handle("open_buzzers")
        press(g, 1, "C", t_us=5000, rnd=bet_round)      # a late copy of a bet press: not an answer
        self.assertEqual(g.mode.answers, {})
        out = g.take_outbox()
        arms = [c for c in out if c["cmd"] == "arm"]
        self.assertEqual(arms[-1]["mode"], "choice")
        self.assertNotEqual(arms[-1]["round"], bet_round)

    def test_no_bet_smallest_floor_and_no_negative_scores(self):
        g, clock = game([wager_round(choice_q("w1"), wager_no_bet="smallest", wager_min_points=500)], players=3,
                        scores_at={1: 100, 2: 1000, 3: 0})
        press(g, 2, "D", t_us=1000)
        clock.advance(21)
        g.tick()
        stakes = g.snapshot("host")["mode"]["wager"]["stakes"]
        self.assertEqual(stakes["1"], {"btn": "A", "pct": 10, "points": 50, "auto": True})   # floor 500 -> 10 %
        self.assertEqual(stakes["3"]["points"], 50)
        g.handle("next")
        press(g, 1, "A", t_us=1000)          # wrong: 100 - 50
        press(g, 2, "A", t_us=1000)          # wrong all in: 1000 - 1000
        press(g, 3, "A", t_us=1000)          # wrong with 0 points: stays 0 (not below 0)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 50, 2: 0, 3: 0})

    def test_negative_scores_when_allowed(self):
        g, clock = game([wager_round(choice_q("w1"), wager_min_points=1000, wager_negative_scores=True)], players=1,
                        scores_at={1: 200})
        press(g, 1, "D", t_us=1000)
        g.handle("next")
        press(g, 1, "A", t_us=1000)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: -800})

    def test_true_false_bets_with_four_buttons_then_answers_with_two(self):
        tf = {"id": "t1", "type": "truefalse", "text": "True?", "correct": True}
        g, clock = make_game(2)
        g.buzzer_timeout_s = 1e9
        quiz, _ = build([wager_round(tf)])
        g.load_quiz(quiz)
        g.take_outbox()
        g.handle("start")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual((arm["mode"], len(arm["leds"])), ("choice", 4))
        g.players[1].score = 1000
        press(g, 1, "C", t_us=1000)
        g.handle("next")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual((arm["mode"], [l["i"] for l in arm["leds"]]), ("truefalse", ["A", "B"]))
        press(g, 1, "A", t_us=1000)
        g.handle("reveal")
        self.assertEqual(scores(g)[1], 1500)

    def test_pause_while_betting_keeps_the_bet_time(self):
        g, clock = game([wager_round(choice_q("w1"))], players=2)
        clock.advance(10)
        g.handle("pause")
        clock.advance(100)
        g.handle("resume")
        g.tick()
        self.assertEqual(g.mode.state, "betting")
        self.assertGreater(g.snapshot("show")["mode"]["time_left_ms"], 9000)
        clock.advance(10.5)
        g.tick()
        self.assertEqual(g.mode.state, "bets_closed")

    def test_reveal_during_bets_is_refused_and_skip_works(self):
        g, clock = game([wager_round(choice_q("w1"))], players=2)
        with self.assertRaises(Exception):
            g.handle("reveal")
        g.handle("skip")
        self.assertEqual(g.phase, "reveal")

    def test_team_bets_together_first_press_counts(self):
        g, clock = game([wager_round(choice_q("w1"))], players=4, start=False, teams=2)
        g.players[1].team = g.players[2].team = 0
        g.players[3].team = g.players[4].team = 1
        g.players[1].score, g.players[2].score = 600, 400     # red team 1000
        g.players[3].score, g.players[4].score = 300, 200     # blue team 500
        g.handle("start")
        self.assertTrue(g.snapshot("show")["mode"]["wager"]["by_team"])
        press(g, 2, "D", t_us=2000)
        press(g, 1, "B", t_us=1000)          # earlier press of the same team: counts (locked = first press)
        press(g, 3, "C", t_us=1000)
        self.assertEqual(g.mode.state, "bets_closed")          # both teams have bet
        stakes = g.snapshot("host")["mode"]["wager"]["stakes"]
        self.assertEqual((stakes["0"]["points"], stakes["1"]["points"]), (250, 250))
        g.handle("next")
        press(g, 1, "B", t_us=1000)          # red right
        press(g, 2, "A", t_us=2000)          # a later press of the same team: ignored
        press(g, 4, "D", t_us=1000)          # blue wrong
        self.assertEqual(g.mode.state, "closed")
        g.handle("reveal")
        snap = g.snapshot("show")
        self.assertEqual(snap["mode"]["team_results"], {"0": 250, "1": -250})
        self.assertEqual(snap["mode"]["team_score_way"], "wager")
        self.assertEqual([t["score"] for t in snap["teams"]], [1250, 250])
        self.assertEqual(scores(g), {1: 600, 2: 400, 3: 300, 4: 200})      # team points, not the players'

    def test_team_each_player_bets_own_points(self):
        g, clock = game([wager_round(choice_q("w1"), wager_teams="each")], players=2, start=False, teams=2)
        g.players[1].team, g.players[2].team = 0, 1
        g.players[1].score = g.players[2].score = 1000
        g.handle("start")
        self.assertFalse(g.snapshot("show")["mode"]["wager"]["by_team"])
        press(g, 1, "C", t_us=1000)
        press(g, 2, "C", t_us=1000)
        g.handle("next")
        press(g, 1, "B", t_us=1000)
        press(g, 2, "C", t_us=1000)
        g.handle("reveal")
        self.assertEqual(scores(g), {1: 1500, 2: 500})

    def test_buzz_question_in_a_wager_round_plays_as_usual_with_a_note(self):
        quiz, warnings = build([wager_round({"id": "b1", "type": "buzz", "text": "Buzz?", "answer": "x"})])
        self.assertTrue(any("only A-D questions take bets" in w for w in warnings))
        g, clock = game([wager_round({"id": "b1", "type": "buzz", "text": "Buzz?", "answer": "x"})], players=2)
        self.assertEqual(g.mode.state, "open")
        self.assertNotIn("wager", g.snapshot("show")["mode"])

    def test_bad_wager_steps_and_quiz_level_round_kind_are_dropped(self):
        quiz, warnings = build([wager_round(choice_q("w1"), wager_steps="5,500")], round_kind="speed")
        self.assertNotIn("wager_steps", quiz["rounds"][0]["settings"])
        self.assertEqual(quiz["settings"], {"round_kind": "speed"})       # kept in the file, not used
        text = " ".join(warnings)
        self.assertIn("2 to 4 numbers from 1 to 100", text)
        self.assertIn("Kind of round only works in a round's own rules; skipped", text)
        self.assertEqual(settings_mod.parse_wager_steps("10, 20%,30"), [10, 20, 30])
        self.assertEqual(settings_mod.resolve({"round_kind": "speed"})[0]["round_kind"], "normal")

    def test_category_falls_back_to_the_round_name_and_three_steps(self):
        g, clock = game([wager_round(choice_q("w1"), wager_steps="20,50,100")], players=2)
        w = g.snapshot("show")["mode"]["wager"]
        self.assertEqual((w["category"], w["steps"], g.snapshot("show")["mode"]["buttons"]),
                         ("Final round", [20, 50, 100], ["A", "B", "C"]))
        press(g, 1, "D", t_us=1000)          # no D with three steps
        self.assertEqual(g.mode.bets, {})


def speed_round(*questions, **rules):
    return {"title": "Speed round", "settings": {"round_kind": "speed", **rules}, "questions": list(questions)}


def tick_for(g, clock, secs, step=0.5):
    t = 0.0
    while t < secs:
        clock.advance(step)
        g.tick()
        t += step


class SpeedRoundTest(unittest.TestCase):
    def rounds(self, **rules):
        return [speed_round(choice_q("s1", points=5000, time=60), {"id": "s2", "type": "buzz", "text": "Buzz?"},
                            choice_q("s3"), **rules),
                {"title": "After", "questions": [choice_q("n1")]}]

    def test_fixed_points_short_time_and_the_next_question_comes_by_itself(self):
        g, clock = game(self.rounds(speed_round_s=60, speed_points=250, speed_question_s=6), players=2)
        snap = g.snapshot("show")
        self.assertEqual(snap["speed"]["count"], 1)
        self.assertEqual(snap["speed"]["total_ms"], 60000)
        self.assertEqual(snap["mode"]["time_total_ms"], 6000)          # the question's own 60 s don't count
        self.assertEqual(snap["question"]["points"], 250)
        self.assertIn("speed_left_ms", snap["mode"])
        press(g, 1, "B", t_us=1000)
        press(g, 2, "A", t_us=1000)
        self.assertEqual(g.phase, "reveal")                              # shown at once (no host needed)
        self.assertEqual(scores(g), {1: 250, 2: 0})
        self.assertEqual(g.snapshot("host")["next"], "Next question now")
        tick_for(g, clock, 2)
        self.assertEqual((g.phase, g.question()["id"]), ("question", "s2"))
        self.assertTrue(g.mode.is_open())                                # buzz-in opens by itself
        press(g, 2, t_us=1000)
        clock.advance(0.05)
        g.tick()
        g.handle("judge_right")
        self.assertEqual(scores(g)[2], 250)
        tick_for(g, clock, 2)
        self.assertEqual(g.question()["id"], "s3")
        self.assertEqual(g.snapshot("show")["speed"]["count"], 3)
        tick_for(g, clock, 6.5)                                          # nobody answers: time is up
        self.assertEqual(g.phase, "reveal")
        tick_for(g, clock, 2.5)
        self.assertEqual(g.phase, "scores")                              # last question of the round
        self.assertEqual(g.snapshot("host")["next"], "Next question")

    def test_the_clock_running_out_ends_the_round_and_skips_the_rest(self):
        g, clock = game(self.rounds(speed_round_s=10, speed_question_s=30), players=2)
        press(g, 1, "B", t_us=1000)
        tick_for(g, clock, 10.5)
        self.assertEqual(g.phase, "reveal")                              # ended with what was answered
        self.assertEqual(scores(g)[1], 300)
        self.assertTrue(g.snapshot("show")["speed"]["over"])
        tick_for(g, clock, 2.5)
        self.assertEqual(g.phase, "scores")
        g.handle("next")
        self.assertEqual(g.question()["id"], "n1")                       # s2 and s3 skipped
        self.assertIsNone(g.snapshot("show").get("speed"))
        self.assertNotIn("s2", g.played)

    def test_a_player_who_buzzed_may_answer_after_the_clock_ran_out(self):
        rounds = [speed_round({"id": "s1", "type": "buzz", "text": "Buzz?"}, choice_q("s2"), speed_round_s=10),
                  {"title": "After", "questions": [choice_q("n1")]}]
        g, clock = game(rounds, players=2, wrong_answer="reopen_all", answer_countdown=False)
        tick_for(g, clock, 5)
        press(g, 1, t_us=1000)
        clock.advance(0.05)
        g.tick()
        self.assertEqual(g.mode.state, "buzzed")
        tick_for(g, clock, 6)
        self.assertEqual((g.phase, g.mode.state), ("question", "buzzed"))   # still answering
        g.handle("judge_wrong")                                          # no reopening: time is up
        self.assertEqual(g.phase, "reveal")
        tick_for(g, clock, 2.5)
        self.assertEqual(g.phase, "scores")

    def test_buzz_question_waits_when_skip_unanswered_is_off(self):
        rounds = [speed_round({"id": "s1", "type": "buzz", "text": "Buzz?"}, speed_skip_unanswered=False,
                              speed_round_s=60, speed_question_s=5)]
        g, clock = game(rounds, players=2)
        tick_for(g, clock, 20)
        self.assertEqual((g.phase, g.mode.state), ("question", "open"))

    def test_pause_stops_the_round_clock(self):
        g, clock = game(self.rounds(speed_round_s=20, speed_question_s=30), players=2)
        tick_for(g, clock, 5)
        g.handle("pause")
        tick_for(g, clock, 100)
        self.assertEqual(g.snapshot("show")["speed"]["left_ms"], 15000)
        g.handle("resume")
        tick_for(g, clock, 14)
        self.assertEqual(g.phase, "question")
        tick_for(g, clock, 1.5)
        self.assertEqual(g.phase, "reveal")

    def test_the_time_left_survives_a_restart(self):
        g, clock = game(self.rounds(speed_round_s=40, speed_question_s=30), players=2)
        tick_for(g, clock, 15)
        data = g.save_data()
        self.assertEqual(data["speed_left"], [0, 25.0])
        g2, clock2 = make_game(2)
        quiz, _ = build(self.rounds(speed_round_s=40, speed_question_s=30))
        g2.load_quiz(quiz)
        g2.restore(data)
        g2.handle("next")
        self.assertEqual(g2.question()["id"], "s1")
        self.assertEqual(g2.snapshot("show")["speed"]["left_ms"], 25000)

    def test_the_scoreboard_announces_the_round_and_next_says_start(self):
        rounds = [{"title": "Warm up", "questions": [choice_q("a1")]}] + self.rounds(speed_round_s=45)
        g, clock = game(rounds, players=2)
        g.handle("reveal")
        g.handle("next")
        self.assertEqual(g.phase, "scores")
        snap = g.snapshot("host")
        self.assertEqual(snap["next_round"], {"title": "Speed round", "kind": "speed", "seconds": 45})
        self.assertEqual(snap["next"], "Start the speed round")

    def test_speed_round_with_teams_scores_for_the_team(self):
        g, clock = game(self.rounds(speed_points=200), players=2, start=False, teams=2)
        g.players[1].team, g.players[2].team = 0, 1
        g.handle("start")
        press(g, 1, "B", t_us=1000)
        press(g, 2, "B", t_us=1000)
        snap = g.snapshot("show")
        self.assertEqual([t["score"] for t in snap["teams"]], [200, 200])


if __name__ == "__main__":
    unittest.main()

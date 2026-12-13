"""Elimination rounds and the lightning bonus (game modes batch 5). Test data only."""
import copy
import unittest

from helpers import make_game, press, scores

from gsb_hub import quiz as quiz_mod
from gsb_hub.commands import CommandError


def choice_q(qid, correct="B", **extra):
    return {"id": qid, "type": "choice", "text": f"Question {qid}?", "options": ["One", "Two", "Three", "Four"],
            "correct": correct, **extra}


def buzz_q(qid):
    return {"id": qid, "type": "buzz", "text": f"Buzz {qid}?", "answer": "x"}


def build(rounds, **settings):
    q = {"format": 1, "title": "Batch 5 test", "settings": dict(settings), "rounds": rounds}
    norm, errors, warnings = quiz_mod.normalize(copy.deepcopy(q))
    assert not errors, errors
    norm["_id"] = "batch5-test"
    return norm, warnings


def game(rounds, players=3, start=True, scores_at=None, **settings):
    g, clock = make_game(players)
    g.buzzer_timeout_s = 1e9
    quiz, _ = build(rounds, **settings)
    g.load_quiz(quiz)
    for pid, sc in (scores_at or {}).items():
        g.players[pid].score = sc
    if start:
        g.handle("start")
    g.take_outbox()
    return g, clock


def elim_round(*questions, **rules):
    return {"title": "Elimination", "settings": {"round_kind": "elimination", **rules}, "questions": list(questions)}


def after_round():
    return {"title": "After", "questions": [choice_q("n1")]}


def lives(g):
    return {int(k): v for k, v in g.snapshot("show")["elimination"]["lives"].items()}


def buzz_in(g, clock, pid):
    press(g, pid, t_us=1000)
    clock.advance(0.05)
    g.tick()


class EliminationTest(unittest.TestCase):
    def test_wrong_answers_cost_lives_and_the_last_one_standing_wins(self):
        qs = [choice_q(f"e{i}") for i in range(1, 6)]
        g, clock = game([elim_round(*qs, lives=2, elimination_win_points=700), after_round()], players=3)
        self.assertEqual(lives(g), {1: 2, 2: 2, 3: 2})
        press(g, 1, "B", t_us=1000)      # right
        press(g, 2, "A", t_us=1000)      # wrong
        press(g, 3, "A", t_us=1000)      # wrong
        g.handle("reveal")
        snap = g.snapshot("show")
        self.assertEqual(lives(g), {1: 2, 2: 1, 3: 1})
        self.assertEqual(snap["elimination"]["lost_now"], [2, 3])
        g.handle("next")
        press(g, 1, "A", t_us=1000)
        press(g, 2, "A", t_us=1000)
        press(g, 3, "B", t_us=1000)
        g.handle("reveal")
        self.assertEqual(lives(g), {1: 1, 2: 0, 3: 1})
        self.assertEqual(g.snapshot("show")["elimination"]["out"], [2])
        g.handle("next")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], [1, 3])                       # the player who is out isn't armed
        press(g, 2, "B", t_us=1000)                                # ignored
        self.assertEqual(g.snapshot("show")["mode"]["players_total"], 2)
        press(g, 1, "B", t_us=1000)
        press(g, 3, "C", t_us=1000)                                # player 3 out: player 1 is the last one
        self.assertEqual(g.phase, "question")                      # (both answered: waits for the host's reveal)
        g.handle("reveal")
        snap = g.snapshot("show")
        self.assertTrue(snap["elimination"]["over"])
        self.assertEqual(snap["elimination"]["winners"], [1])
        self.assertEqual(g.snapshot("host")["next"], "Show the winner")
        g.handle("next")
        self.assertEqual(g.phase, "scores")                        # the winner screen, the rest of the round skipped
        self.assertIn("elimination", g.snapshot("show"))
        g.handle("next")
        self.assertEqual(g.question()["id"], "n1")
        self.assertNotIn("elimination", g.snapshot("show"))
        bonus = [e for e in g.score_log if e["reason"] == "last one standing"]
        self.assertEqual([(e["player"], e["delta"]) for e in bonus], [(1, 700)])

    def test_out_buzzers_go_dark_and_come_back(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), choice_q("e3"), lives=1, elimination_end="round_end"),
                         after_round()], players=3)
        press(g, 1, "A", t_us=1000)
        press(g, 2, "B", t_us=1000)
        press(g, 3, "B", t_us=1000)
        g.handle("reveal")
        out = g.take_outbox()
        dark = [c for c in out if c["cmd"] == "led" and c["to"] == [1]]
        self.assertTrue(any(l == {"i": "dome", "fx": "off"} for c in dark for l in c["leds"]))
        g.handle("adjust_lives", {"player": 1, "delta": 1})        # the host brings player 1 back
        self.assertEqual(lives(g)[1], 1)
        self.assertEqual(g.snapshot("show")["elimination"]["out"], [])
        back = [c for c in g.take_outbox() if c["cmd"] == "led" and c["to"] == [1]]
        self.assertTrue(any(l == {"i": "dome", "fx": "auto"} for c in back for l in c["leds"]))
        g.handle("next")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], "all")

    def test_nobody_is_out_when_everyone_left_would_be(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), lives=1), after_round()], players=2)
        press(g, 1, "A", t_us=1000)
        press(g, 2, "C", t_us=1000)
        g.handle("reveal")
        snap = g.snapshot("show")["elimination"]
        self.assertTrue(snap["saved"])
        self.assertEqual(lives(g), {1: 1, 2: 1})
        self.assertFalse(snap["over"])

    def test_no_answer_costs_a_life_only_with_the_setting(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), lose_life_on="wrong_or_no_answer"), after_round()],
                        players=3)
        press(g, 1, "B", t_us=1000)
        g.handle("reveal")
        self.assertEqual(lives(g), {1: 3, 2: 2, 3: 2})
        g2, _ = game([elim_round(choice_q("e1"), choice_q("e2")), after_round()], players=3)
        press(g2, 1, "B", t_us=1000)
        g2.handle("reveal")
        self.assertEqual(lives(g2), {1: 3, 2: 3, 3: 3})

    def test_buzz_wrong_costs_a_life_at_once_and_out_players_cant_buzz(self):
        g, clock = game([elim_round(buzz_q("b1"), buzz_q("b2"), lives=1, wrong_answer="reopen_all"), after_round()],
                        players=3)
        buzz_in(g, clock, 1)
        g.handle("judge_wrong")
        self.assertEqual(lives(g)[1], 0)
        self.assertNotIn(1, g.mode.eligible())
        press(g, 1, t_us=1000)
        clock.advance(0.05)
        g.tick()
        self.assertNotEqual(g.mode.state, "buzzed")                # player 1 is out: the press is ignored
        buzz_in(g, clock, 2)
        g.handle("judge_wrong")                                    # 2 out: player 3 is the last one standing
        self.assertEqual(g.phase, "question")                      # the question goes on for player 3
        buzz_in(g, clock, 3)
        g.handle("judge_right")
        snap = g.snapshot("show")["elimination"]
        self.assertEqual((snap["over"], snap["winners"]), (True, [3]))
        self.assertEqual(scores(g)[3], 1000 + 500)

    def test_out_players_may_keep_playing_for_points(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), choice_q("e3"), lives=1, out_players_watch=False,
                                    elimination_end="round_end"), after_round()], players=3)
        press(g, 1, "A", t_us=1000)
        press(g, 2, "B", t_us=1000)
        press(g, 3, "B", t_us=1000)
        g.handle("reveal")
        g.handle("next")
        self.assertEqual([c for c in g.take_outbox() if c["cmd"] == "arm"][-1]["to"], "all")
        press(g, 1, "B", t_us=1000)
        g.handle("reveal")
        self.assertGreater(g.snapshot("show")["mode"]["results"]["1"]["points"], 0)
        self.assertEqual(lives(g)[1], 0)                           # still out: can't win

    def test_round_end_most_lives_wins_with_ties(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), lives=3, elimination_end="round_end"), after_round()],
                        players=3)
        press(g, 1, "B", t_us=1000)
        press(g, 2, "B", t_us=1000)
        press(g, 3, "A", t_us=1000)
        g.handle("reveal")
        g.handle("next")
        g.handle("skip")
        snap = g.snapshot("show")["elimination"]
        self.assertTrue(snap["over"])
        self.assertEqual(snap["winners"], [1, 2])

    def test_teams_last_team_standing(self):
        g, clock = game([elim_round(choice_q("e1"), choice_q("e2"), lives=1), after_round()], players=4, start=False,
                        teams=2)
        g.players[1].team = g.players[2].team = 0
        g.players[3].team = g.players[4].team = 1
        g.handle("start")
        press(g, 1, "B", t_us=1000)
        press(g, 2, "A", t_us=1000)
        press(g, 3, "A", t_us=1000)
        press(g, 4, "A", t_us=1000)
        g.handle("reveal")
        snap = g.snapshot("show")
        e = snap["elimination"]
        self.assertTrue(e["over"])
        self.assertEqual((e["win_teams"], e["winners"]), ([0], [1]))
        self.assertEqual(snap["teams"][0]["score"], scores(g)[1] + scores(g)[2] + 500)

    def test_lives_survive_a_restart(self):
        rounds = [elim_round(choice_q("e1"), choice_q("e2"), choice_q("e3")), after_round()]
        g, clock = game(rounds, players=2)
        press(g, 1, "A", t_us=1000)
        g.handle("reveal")
        data = g.save_data()
        g2, _ = make_game(2)
        g2.load_quiz(build(rounds)[0])
        g2.restore(data)
        g2.handle("next")
        self.assertEqual(g2.question()["id"], "e2")
        self.assertEqual(lives(g2), {1: 2, 2: 3})

    def test_lives_commands_only_in_an_elimination_round(self):
        g, clock = game([after_round()], players=2)
        with self.assertRaises(CommandError):
            g.handle("adjust_lives", {"player": 1, "delta": 1})

    def test_scoreboard_announces_the_round(self):
        g, clock = game([{"title": "Warm up", "questions": [choice_q("a1")]}, elim_round(choice_q("e1"), lives=4)],
                        players=2)
        g.handle("reveal")
        g.handle("next")
        snap = g.snapshot("host")
        self.assertEqual(snap["next_round"]["kind"], "elimination")
        self.assertEqual(snap["next_round"]["lives"], 4)
        self.assertEqual(snap["next"], "Start the elimination round")


def light_round(*questions, **rules):
    return {"title": "Bonus", "settings": {"round_kind": "lightning", **rules}, "questions": list(questions)}


def tick_for(g, clock, secs, step=0.5):
    t = 0.0
    while t < secs:
        clock.advance(step)
        g.tick()
        t += step


class LightningTest(unittest.TestCase):
    def qs(self, n=4):
        return [choice_q(f"l{i}") for i in range(1, n + 1)]

    def test_the_leader_plays_and_the_pot_doubles(self):
        g, clock = game([light_round(*self.qs(4), lightning_questions=3, lightning_start_pot=100), after_round()],
                        players=3, scores_at={1: 500, 2: 900, 3: 200})
        snap = g.snapshot("show")
        self.assertEqual(g.mode.state, "intro")
        self.assertEqual(snap["lightning"]["player"], 2)
        self.assertEqual(snap["question"]["text"], "")                  # the show presents the player first
        self.assertEqual(snap["lightning"]["ladder"], [100, 200, 400])
        self.assertEqual(g.snapshot("host")["next"], "Start the bonus")
        g.handle("next")
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], [2])
        self.assertEqual(g.snapshot("show")["mode"]["time_total_ms"], 6000)
        press(g, 1, "B", t_us=1000)                                     # not playing: ignored
        self.assertEqual(g.phase, "question")
        press(g, 2, "B", t_us=1000)
        self.assertEqual(g.phase, "reveal")                             # one answer: shown at once
        self.assertEqual(g.snapshot("show")["lightning"]["pot"], 100)
        self.assertEqual(g.snapshot("host")["next"], "Next question now")
        tick_for(g, clock, 3)                                           # the next question by itself
        self.assertEqual((g.phase, g.question()["id"], g.mode.state), ("question", "l2", "open"))
        press(g, 2, "B", t_us=1000)
        tick_for(g, clock, 3)
        press(g, 2, "B", t_us=1000)
        snap = g.snapshot("show")["lightning"]
        self.assertEqual((snap["pot"], snap["over"], snap["result"], snap["awarded"]), (400, True, "won", 400))
        self.assertEqual(scores(g)[2], 900 + 400)
        tick_for(g, clock, 5)
        self.assertEqual(g.phase, "reveal")                             # over: the host moves on
        g.handle("next")
        self.assertEqual(g.phase, "scores")
        g.handle("next")
        self.assertEqual(g.question()["id"], "n1")                      # l4 not played (3 questions at most)

    def test_wrong_answer_loses_or_keeps_the_pot(self):
        for wrong, expect in (("lose_pot", 1000), ("keep_pot", 1200)):
            g, clock = game([light_round(*self.qs(3), lightning_wrong=wrong), after_round()], players=2,
                            scores_at={1: 1000, 2: 0})
            g.handle("next")
            press(g, 1, "B", t_us=1000)
            tick_for(g, clock, 3)
            press(g, 1, "A", t_us=1000)                                 # wrong: the bonus ends
            snap = g.snapshot("show")["lightning"]
            self.assertTrue(snap["over"])
            self.assertEqual(snap["result"], "lost" if wrong == "lose_pot" else "kept")
            self.assertEqual(scores(g)[1], expect)
            g.handle("next")
            self.assertEqual(g.phase, "scores")

    def test_no_answer_in_time_ends_the_bonus(self):
        g, clock = game([light_round(*self.qs(2), lightning_time_s=5), after_round()], players=2, scores_at={1: 10})
        g.handle("next")
        tick_for(g, clock, 5.5)
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.snapshot("show")["lightning"]["result"], "lost")

    def test_host_picks_the_player(self):
        g, clock = game([light_round(*self.qs(2), lightning_player="host_picks"), after_round()], players=3)
        self.assertIsNone(g.snapshot("show")["lightning"]["player"])
        with self.assertRaises(CommandError):
            g.handle("next")                                            # nobody chosen yet
        g.handle("lightning_pick", {"player": 3})
        g.handle("next")
        self.assertEqual([c for c in g.take_outbox() if c["cmd"] == "arm"][-1]["to"], [3])
        with self.assertRaises(CommandError):
            g.handle("lightning_pick", {"player": 1})                   # the bonus has started

    def test_teams_the_leading_team_plays_first_press_counts(self):
        g, clock = game([light_round(*self.qs(2)), after_round()], players=4, start=False, teams=2)
        g.players[1].team = g.players[2].team = 0
        g.players[3].team = g.players[4].team = 1
        g.players[3].score = 500
        g.handle("start")
        self.assertEqual(g.snapshot("show")["lightning"]["team"], 1)
        g.handle("next")
        self.assertEqual([c for c in g.take_outbox() if c["cmd"] == "arm"][-1]["to"], [3, 4])
        press(g, 4, "B", t_us=1000)
        self.assertEqual(g.phase, "reveal")
        tick_for(g, clock, 3)
        press(g, 3, "B", t_us=1000)
        snap = g.snapshot("show")
        self.assertEqual(snap["lightning"]["awarded"], 400)
        self.assertEqual(snap["teams"][1]["score"], 500 + 400)
        self.assertEqual(scores(g)[3], 500)                             # team points, not the player's

    def test_buzz_question_the_player_answers_out_loud(self):
        g, clock = game([light_round(buzz_q("b1"), choice_q("l2")), after_round()], players=2, scores_at={1: 100},
                        countdown_runs_out="host")
        g.handle("next")
        self.assertEqual((g.mode.state, g.mode.winner), ("buzzed", 1))
        self.assertEqual(g.snapshot("show")["mode"]["countdown_total_ms"], 6000)
        with self.assertRaises(CommandError):
            g.handle("reveal")                                          # judge first
        g.handle("judge_right")
        self.assertEqual(g.snapshot("show")["lightning"]["pot"], 200)
        tick_for(g, clock, 3)
        self.assertEqual(g.question()["id"], "l2")

    def test_picture_reveal_in_a_lightning_round_plays_as_usual_with_a_note(self):
        pr = {"id": "p1", "type": "picture_reveal", "text": "Who?", "picture": "media/x.png", "answer": "x"}
        quiz, warnings = build([light_round(pr)])
        self.assertTrue(any("picture reveal can't be a lightning bonus question" in w for w in warnings))

    def test_the_bonus_survives_a_restart(self):
        rounds = [light_round(*self.qs(4)), after_round()]
        g, clock = game(rounds, players=2, scores_at={2: 50})
        g.handle("next")
        press(g, 2, "B", t_us=1000)
        data = g.save_data()
        g2, _ = make_game(2)
        g2.load_quiz(build(rounds)[0])
        g2.restore(data)
        g2.handle("next")
        snap = g2.snapshot("show")["lightning"]
        self.assertEqual((g2.question()["id"], snap["pot"], snap["count"], snap["player"], g2.mode.state),
                         ("l2", 200, 2, 2, "open"))

    def test_scoreboard_announces_who_plays(self):
        g, clock = game([{"title": "Warm up", "questions": [choice_q("a1")]}, light_round(*self.qs(2))], players=2,
                        scores_at={1: 10, 2: 300})
        g.handle("reveal")
        g.handle("next")
        info = g.snapshot("host")["next_round"]
        self.assertEqual((info["kind"], info["player"], info["questions"]), ("lightning", 2, 2))


class PagesTest(unittest.TestCase):
    """The show and host pages in an elimination round and a lightning bonus, in a headless browser
    (skipped without Edge / Chrome)."""

    def test_pages(self):
        import os
        import shutil
        import sys
        import tempfile
        from helpers import TempDir
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
        from show_screens import Shooter, find_browser
        if not find_browser():
            self.skipTest("needs Edge or Chrome")
        from gsb_hub.auth import HostAuth
        from gsb_hub.hub import Hub
        from gsb_hub.web import serve
        tmp = TempDir("gsb_batch5_pages_")
        q = {"format": 1, "title": "Batch 5 pages", "settings": {},
             "rounds": [elim_round(choice_q("e1"), choice_q("e2"), lives=1),
                        light_round(choice_q("l1"), choice_q("l2"), lightning_time_s=60)]}
        quiz_mod.save(os.path.join(tmp.path, "quizzes", "b5"), q)
        hub = Hub(tmp.path, "none", dev=True)
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_batch5_pages_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            c = hub.command
            c("load_quiz", {"quiz_id": "b5"})
            for pid in (1, 2, 3):
                c("sim_press", {"player": pid})
            c("start")
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine")
            self.assertEqual(dom.count('class="hearts"'), 3)
            self.assertIn("Elimination · 3  left", dom.replace("&middot;", "·").replace("&nbsp;", " "))
            c("sim_press", {"player": 1, "btn": "B"})
            c("sim_press", {"player": 2, "btn": "A"})
            c("sim_press", {"player": 3, "btn": "A"})
            c("reveal")
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertEqual(dom.count('class="outtag'), 2)               # two players just knocked out
            self.assertTrue(hub.snapshot("show")["elimination"]["over"])
            c("next")
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertIn("LAST ONE STANDING", dom)
            dom = sh.dump("/host/?once=1&test=1", budget=4000)
            self.assertIn("Winner: Player 1", dom)
            c("next")                                                     # the lightning bonus: intro
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertIn("LIGHTNING BONUS", dom)
            self.assertNotIn("Question l1?", dom)                         # the question stays hidden
            dom = sh.dump("/host/?once=1&test=1", budget=4000)
            self.assertIn("Start the bonus", dom)
            self.assertEqual(dom.count('data-cmd="lightning_pick"'), 3)
            c("next")
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertIn('class="lt-ladder"', dom)
            self.assertIn("POT", dom)
            self.assertIn("Question l1?", dom)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

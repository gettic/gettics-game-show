"""Team play: settings, joining and picking teams, team scores, buzz-in / steal / A-D / closest number / picture
reveal with teams, the glow band lights, save and resume. Test data only."""
import copy
import json
import unittest

from helpers import SAMPLE_QUIZ, make_game, press, scores

from gsb_hub import quiz as quiz_mod
from gsb_hub import settings as settings_mod
from gsb_hub.commands import CommandError
from gsb_hub.engine import Game


def team_quiz(questions=None, **settings):
    q = copy.deepcopy(SAMPLE_QUIZ)
    if questions is not None:
        q["rounds"] = [{"title": "Round 1", "questions": questions}]
    q["settings"] = dict(settings)
    norm, errors, warnings = quiz_mod.normalize(q)
    assert not errors, errors
    norm["_id"] = "team-quiz"
    return norm


def team_game(players=4, questions=None, start=False, **settings):
    """N players; with 2 teams they alternate: 1, 3 -> team 0 and 2, 4 -> team 1 (smallest team first)."""
    settings.setdefault("teams", 2)
    g, clock = make_game(0)
    g.set_pairs({f"24:6F:28:00:00:{i:02X}": i for i in range(1, players + 1)})
    g.load_quiz(team_quiz(questions, **settings))
    for i in range(1, players + 1):
        press(g, i, rnd=0, t_us=None, press_no=500 + i)
    g.take_outbox()
    if start:
        g.handle("start")
        g.take_outbox()
    return g, clock


def buzz(g, clock, *pids):
    for i, pid in enumerate(pids):
        press(g, pid, t_us=1000 + i * 100_000)
    clock.advance(0.05)
    g.tick()


def team_scores(g):
    return {t["index"]: t["score"] for t in g.snapshot("show")["teams"]}


CHOICE = {"id": "c1", "type": "choice", "text": "Pick", "options": ["W", "X", "Y", "Z"], "correct": "A"}


class TeamSettingsTest(unittest.TestCase):
    def test_off_by_default(self):
        g, _ = make_game(3)
        s = g.snapshot("show")
        self.assertIsNone(s["teams"])
        self.assertFalse(g.teams_on())

    def test_names_and_colors_fall_back_per_place(self):
        out, _ = settings_mod.resolve({"teams": 3, "team_names": "Nerds, ,", "team_colors": "#112233,bad"})
        teams = settings_mod.team_list(out)
        self.assertEqual([t["name"] for t in teams], ["Nerds", "Blue team", "Yellow team"])
        self.assertEqual([t["color"] for t in teams], ["#112233", "#3d8bfd", "#f2c94c"])

    def test_one_team_means_no_teams(self):
        out, warnings = settings_mod.resolve({"teams": 1})
        self.assertEqual(out["teams"], 0)
        self.assertTrue(any("Teams is set to 1" in w for w in warnings))

    def test_team_rules_are_for_the_whole_quiz(self):
        _, _, warnings = settings_mod.resolve_round(settings_mod.defaults(), {"teams": 2, "team_choice_score": "best"})
        self.assertTrue(any("whole quiz" in w for w in warnings))
        merged, keep, _ = settings_mod.resolve_round(settings_mod.defaults(), {"team_choice_score": "best"})
        self.assertEqual(keep, {"team_choice_score": "best"})


class JoiningTest(unittest.TestCase):
    def test_new_players_fill_the_smallest_team(self):
        g, _ = team_game(5, teams=3)
        self.assertEqual([g.players[i].team for i in range(1, 6)], [0, 1, 2, 0, 1])
        s = g.snapshot("show")
        self.assertEqual(s["teams"][0]["members"], [1, 4])
        self.assertEqual(s["teams"][0]["name"], "Red team")
        self.assertEqual([p["team"] for p in s["players"]], [0, 1, 2, 0, 1])

    def test_buttons_pick_the_team_in_the_lobby(self):
        g, _ = team_game(0, teams=2, team_pick="buttons")
        g.set_pairs({"24:6F:28:00:00:01": 1, "24:6F:28:00:00:02": 2})
        press(g, 1, btn="B", rnd=0, t_us=None, press_no=1)       # joins straight into team B
        press(g, 2, btn="dome", rnd=0, t_us=None, press_no=2)    # joins the smallest team (A)
        self.assertEqual((g.players[1].team, g.players[2].team), (1, 0))
        press(g, 2, btn="B", rnd=0, t_us=None, press_no=3)       # changes their mind
        press(g, 1, btn="D", rnd=0, t_us=None, press_no=4)       # there is no 4th team: ignored
        self.assertEqual((g.players[1].team, g.players[2].team), (1, 1))

    def test_buttons_light_the_team_colors_in_the_lobby(self):
        g, _ = make_game(0)
        g.load_quiz(team_quiz(teams=2, team_pick="buttons"))
        leds = [c for c in g.take_outbox() if c["cmd"] == "led" and c["to"] == "all" and
                any(x["i"] == "A" and x.get("c") for x in c["leds"])]
        self.assertEqual(leds[-1]["leds"], [{"i": "A", "c": "#e0454c", "fx": "solid"},
                                            {"i": "B", "c": "#3d8bfd", "fx": "solid"}])

    def test_host_buttons_ignore_side_buttons_in_the_lobby(self):
        g, _ = team_game(2)
        press(g, 1, btn="B", rnd=0, t_us=None, press_no=9)
        self.assertEqual(g.players[1].team, 0)

    def test_set_team_and_shuffle(self):
        g, _ = team_game(6, teams=3)
        g.handle("set_team", {"player": 1, "team": 2})
        self.assertEqual(g.players[1].team, 2)
        with self.assertRaises(CommandError):
            g.handle("set_team", {"player": 1, "team": 3})
        for _ in range(5):
            g.handle("shuffle_teams")
            sizes = sorted(len(g.team_members(t)) for t in range(3))
            self.assertEqual(sizes, [2, 2, 2])
        g.handle("start")
        with self.assertRaises(CommandError):
            g.handle("shuffle_teams")                         # not during a question

    def test_team_commands_need_teams(self):
        g, _ = make_game(2)
        for cmd, args in (("set_team", {"player": 1, "team": 0}), ("shuffle_teams", {}),
                          ("adjust_team_score", {"team": 0, "delta": 5})):
            with self.assertRaises(CommandError):
                g.handle(cmd, args)

    def test_loading_a_team_quiz_puts_everyone_in_a_team(self):
        g, _ = make_game(4)
        g.load_quiz(team_quiz(teams=2))
        self.assertEqual(sorted(len(g.team_members(t)) for t in range(2)), [2, 2])
        g.load_quiz(team_quiz(teams=0))
        self.assertIsNone(g.snapshot("show")["teams"])


class LightsTest(unittest.TestCase):
    def test_band_glows_in_the_team_color_after_every_arm(self):
        g, _ = team_game(4)
        g.handle("start")
        out = g.take_outbox()
        arm_i = next(i for i, c in enumerate(out) if c["cmd"] == "arm")
        bands = [c for c in out[arm_i:] if c["cmd"] == "led" and c["leds"][0]["i"] == "band"]
        self.assertEqual([(c["to"], c["leds"][0]["c"]) for c in bands], [([1, 3], "#e0454c"), ([2, 4], "#3d8bfd")])

    def test_band_again_after_a_radio_restart(self):
        g, _ = team_game(2)
        g.radio_event({"ev": "hello", "role": "hub_radio", "proto": 1, "fw": "t", "boot": "b1", "new_boot": True})
        out = g.take_outbox()
        self.assertTrue(any(c["cmd"] == "led" and c["leds"][0]["i"] == "band" for c in out))

    def test_no_band_commands_without_teams(self):
        g, _ = make_game(3, start=True)
        self.assertFalse(any(c["cmd"] == "led" and any(x["i"] == "band" for x in c["leds"])
                             for c in g.take_outbox() if c["cmd"] == "led"))


class BuzzTeamsTest(unittest.TestCase):
    def test_right_buzz_scores_for_the_team(self):
        g, clock = team_game(4, start=True)
        buzz(g, clock, 3)
        g.handle("judge_right")
        self.assertEqual(scores(g)[3], 1000)
        self.assertEqual(team_scores(g), {0: 1000, 1: 0})
        self.assertEqual(g.snapshot("show")["team_ranking"], [0, 1])

    def test_one_try_per_team_locks_the_whole_team(self):
        g, clock = team_game(4, start=True)
        buzz(g, clock, 1, 3, 2)
        self.assertEqual([e["player"] for e in g.mode.queue], [2])        # teammate 3 is not "next"
        g.handle("judge_wrong")
        self.assertEqual(sorted(g.mode.locked_out), [1, 3])
        arm = [c for c in g.take_outbox() if c["cmd"] == "arm"][-1]
        self.assertEqual(arm["to"], [2, 4])

    def test_without_one_try_teammates_may_buzz_again(self):
        g, clock = team_game(4, start=True, team_one_buzz=False)
        buzz(g, clock, 1)
        g.handle("judge_wrong")
        self.assertEqual(g.mode.locked_out, [1])
        self.assertIn(3, g.mode.eligible())

    def test_reopen_all_with_one_try_still_locks_the_team(self):
        g, clock = team_game(4, start=True, wrong_answer="reopen_all")
        buzz(g, clock, 2)
        g.handle("judge_wrong")
        self.assertEqual(g.mode.eligible(), [1, 3])

    def test_steal_goes_to_the_next_team(self):
        g, clock = team_game(6, start=True, teams=3, wrong_answer="steal_next", steal_tries=2)
        # teams: 0 = 1, 4; 1 = 2, 5; 2 = 3, 6
        buzz(g, clock, 1, 4, 5, 2, 6)
        self.assertEqual([e["player"] for e in g.mode.queue], [5, 6])
        g.handle("judge_wrong")
        self.assertEqual(g.mode.winner, 5)
        self.assertTrue(g.mode.stealing)
        g.handle("judge_wrong")
        self.assertEqual(g.mode.winner, 6)
        g.handle("judge_right")
        self.assertEqual(team_scores(g), {0: 0, 1: 0, 2: 500})

    def test_steal_never_goes_back_to_the_wrong_team(self):
        g, clock = team_game(4, start=True, wrong_answer="steal_next", team_one_buzz=False)
        buzz(g, clock, 1)
        g.handle("judge_wrong")                      # nobody in line: open for the others
        self.assertEqual(g.mode.state, "open")
        self.assertEqual(g.mode.eligible(), [2, 4])  # not teammate 3

    def test_picture_reveal_with_teams(self):
        g, clock = team_game(4, start=True, questions=[
            {"id": "p1", "type": "picture_reveal", "text": "What?", "picture": "media/x.png", "answer": "X"}])
        clock.advance(4)
        g.tick()
        buzz(g, clock, 2)
        g.handle("judge_right")
        self.assertEqual(team_scores(g)[1], scores(g)[2])
        self.assertGreater(scores(g)[2], 0)


class ChoiceTeamsTest(unittest.TestCase):
    def answer(self, way, picks, players=4, extra=None):
        q = dict(CHOICE)
        g, clock = team_game(players, start=True, questions=[q], team_choice_score=way, choice_points="fixed",
                             choice_wrong_penalty=100, **(extra or {}))
        for pid, b in picks.items():
            press(g, pid, btn=b, t_us=1000)
        g.handle("reveal")
        return g

    def test_sum(self):
        g = self.answer("sum", {1: "A", 3: "A", 2: "A", 4: "B"})
        self.assertEqual(team_scores(g), {0: 2000, 1: 900})
        self.assertEqual(scores(g), {1: 1000, 2: 1000, 3: 1000, 4: -100})
        self.assertEqual(g.snapshot("show")["mode"]["team_results"], {"0": 2000, "1": 900})

    def test_average_counts_no_answer_as_zero(self):
        g = self.answer("average", {1: "A", 2: "A", 4: "B"})
        self.assertEqual(team_scores(g), {0: 500, 1: 450})
        self.assertEqual(scores(g), {1: 0, 2: 0, 3: 0, 4: 0})      # the points went to the teams
        self.assertEqual(g.snapshot("show")["mode"]["team_score_way"], "average")

    def test_best(self):
        g = self.answer("best", {1: "B", 3: "A", 2: "B", 4: "C"})
        self.assertEqual(team_scores(g), {0: 1000, 1: -100})

    def test_closest_number_near_points_count_for_the_team(self):
        q = {"id": "n1", "type": "number", "text": "How many?", "answer": 15,
             "ranges": [{"from": None, "to": 9}, {"from": 10, "to": 19}, {"from": 20, "to": 29}, {"from": 30, "to": None}]}
        g, clock = team_game(2, start=True, questions=[q], number_points="fixed", team_choice_score="best")
        press(g, 1, btn="C", t_us=1000)                     # next to it: half
        press(g, 2, btn="B", t_us=1000)
        g.handle("reveal")
        self.assertEqual(team_scores(g), {0: 500, 1: 1000})


class HostAndSaveTest(unittest.TestCase):
    def test_adjust_team_score(self):
        g, _ = team_game(2)
        g.handle("adjust_team_score", {"team": 1, "delta": 300})
        self.assertEqual(team_scores(g), {0: 0, 1: 300})
        self.assertEqual(scores(g), {1: 0, 2: 0})
        with self.assertRaises(CommandError):
            g.handle("adjust_team_score", {"team": 2, "delta": 1})
        g.handle("new_game")
        self.assertEqual(team_scores(g), {0: 0, 1: 0})

    def test_a_player_takes_their_points_to_the_new_team(self):
        g, _ = team_game(2)
        g.handle("adjust_score", {"player": 1, "delta": 400})
        g.handle("set_team", {"player": 1, "team": 1})
        self.assertEqual(team_scores(g), {0: 0, 1: 400})

    def test_teams_survive_a_restart(self):
        g, _ = team_game(4)
        g.handle("set_team", {"player": 1, "team": 1})
        g.handle("adjust_team_score", {"team": 0, "delta": 250})
        data = json.loads(json.dumps(g.save_data()))
        g2 = Game(dev=True)
        g2.load_quiz(g.quiz)
        g2.restore(data)
        self.assertEqual({p: g2.players[p].team for p in g2.players}, {1: 1, 2: 1, 3: 0, 4: 1})
        self.assertEqual(g2.team_points[0], 250)
        self.assertEqual(g2.snapshot("show")["teams"][0]["score"], 250)


class PagesTest(unittest.TestCase):
    """The show, host and editor pages with teams, in a headless browser (skipped without Edge / Chrome)."""

    def test_pages_show_the_teams(self):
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
        tmp = TempDir("gsb_teams_pages_")
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["settings"] = {"teams": 2, "team_names": "Owls,Foxes", "team_pick": "buttons", "scoreboard_when": "on_command"}
        quiz_mod.save(os.path.join(tmp.path, "quizzes", "teams"), q)
        hub = Hub(tmp.path, "none", dev=True)
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_teams_pages_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            c = hub.command
            c("load_quiz", {"quiz_id": "teams"})
            c("sim_press", {"player": 1, "btn": "B"})
            c("sim_press", {"player": 2})
            c("sim_press", {"player": 3})
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine")
            self.assertEqual(dom.count('class="tcol"'), 2)
            self.assertIn("Pick your team with the A-D buttons", dom)
            self.assertRegex(dom, r'(?s)<span class="tn">Foxes</span>.*Player 1')
            dom = sh.dump("/host/?once=1&test=1", budget=4000)
            self.assertIn('data-cmd="set_team"', dom)
            self.assertIn("Shuffle teams", dom)
            c("start")
            c("sim_press", {"player": 1})
            import time
            time.sleep(0.2)
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertIn('class="tcolor"', dom)              # "Foxes · Buzzed in first"
            self.assertEqual(dom.count('class="tgroup"'), 2)
            c("judge_right")
            c("show_scores")
            dom = sh.dump("/show/?once=1&test=1", budget=4000)
            self.assertIn("TEAM SCORES", dom)
            self.assertEqual(dom.count('class="row team'), 2)
            dom = sh.dump("/host/?once=1&test=1", budget=4000)
            self.assertIn('data-cmd="adjust_team_score"', dom)
            dom = sh.dump("/editor/?test=1&open=teams&sel=settings", budget=8000)
            self.assertNotIn("data-js-error", dom)
            self.assertEqual(dom.count('data-tcolor="'), 4)
            self.assertIn('data-set="team_choice_score"', dom)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

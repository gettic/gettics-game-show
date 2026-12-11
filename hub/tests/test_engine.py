import json
import unittest

from helpers import FakeClock, make_game, mac, press, sample_quiz, scores

from gsb_hub.commands import CommandError
from gsb_hub.engine import Game


class SoundClipTest(unittest.TestCase):
    def test_play_sound_again(self):
        g, clock = make_game(2, start=True)
        with self.assertRaises(CommandError):          # first question has no sound
            g.handle("play_sound")
        g.quiz["rounds"][0]["questions"][0]["sound"] = "media/tune.mp3"
        before = g.snapshot("show")["sound"]["replay"]
        g.handle("play_sound")
        s = g.snapshot("show")
        self.assertEqual((s["sound"]["replay"], s["question"]["sound"]), (before + 1, "media/tune.mp3"))


class FlowTest(unittest.TestCase):
    def test_next_walks_the_whole_show(self):
        g, clock = make_game(1)
        phases = []
        for _ in range(12):
            try:
                g.handle("next")
            except CommandError:
                break
            phases.append((g.phase, g.pos))
        # buzz b1 -> reveal -> b2 -> reveal -> scores (end of round 1) -> c1 -> reveal -> t1 -> reveal -> scores
        self.assertEqual([p for p, _ in phases],
                         ["question", "reveal", "question", "reveal", "scores", "question", "reveal",
                          "question", "reveal", "scores", "finished"])

    def test_scoreboard_after_each_question(self):
        g, _ = make_game(1, scoreboard_when="after_question")
        g.handle("next"); g.handle("next"); g.handle("next")
        self.assertEqual(g.phase, "scores")

    def test_scoreboard_only_on_command(self):
        g, _ = make_game(1, scoreboard_when="on_command")
        g.handle("next"); g.handle("next"); g.handle("next")
        self.assertEqual((g.phase, g.pos), ("question", (0, 1)))
        g.handle("next")
        g.handle("show_scores")
        self.assertEqual(g.phase, "scores")

    def test_start_needs_players(self):
        g = Game(clock=FakeClock())
        g.load_quiz(sample_quiz())
        with self.assertRaises(CommandError):
            g.handle("start")

    def test_commands_check_their_arguments(self):
        g, _ = make_game(1)
        for cmd, args in (("rename_player", {"player": 1}), ("rename_player", {"player": "1", "name": "x"}),
                          ("adjust_score", {"player": 1, "delta": True}), ("next", {"x": 1}), ("nope", {})):
            with self.assertRaises(CommandError):
                g.handle(cmd, args)

    def test_sim_press_only_in_dev_mode(self):
        g = Game(clock=FakeClock(), dev=False)
        g.load_quiz(sample_quiz())
        with self.assertRaises(CommandError):
            g.handle("sim_press", {"player": 1})

    def test_host_score_and_name_controls(self):
        g, _ = make_game(2)
        g.handle("rename_player", {"player": 1, "name": "  Anna   Lee "})
        g.handle("adjust_score", {"player": 2, "delta": 50})
        g.handle("set_score", {"player": 1, "score": 300})
        self.assertEqual(g.players[1].name, "Anna Lee")
        self.assertTrue(g.players[1].named)
        self.assertEqual(scores(g), {1: 300, 2: 50})
        self.assertEqual(g.snapshot("show")["ranking"], [1, 2])


class RadioTest(unittest.TestCase):
    def test_pairing_assigns_ids_in_lobby(self):
        g = Game(clock=FakeClock())
        g.load_quiz(sample_quiz())
        g.radio_event({"ev": "pair_req", "n": 1, "mac": "aa:bb:cc:dd:ee:01", "bid": 0, "btns": [], "leds": 5})
        g.radio_event({"ev": "pair_req", "n": 2, "mac": "AA:BB:CC:DD:EE:02", "bid": 7, "btns": [], "leds": 5})
        self.assertEqual(g.pairs, {"AA:BB:CC:DD:EE:01": 1, "AA:BB:CC:DD:EE:02": 7})
        self.assertTrue(g.pairs_dirty)
        assigns = [c for c in g.take_outbox() if c["cmd"] == "assign"]
        self.assertEqual([(a["mac"], a["bid"]) for a in assigns],
                         [("AA:BB:CC:DD:EE:01", 1), ("AA:BB:CC:DD:EE:02", 7)])

    def test_no_pairing_outside_lobby_unless_opened(self):
        g, _ = make_game(1, start=True)
        g.radio_event({"ev": "pair_req", "n": 9, "mac": "AA:00:00:00:00:09", "bid": 0})
        self.assertNotIn("AA:00:00:00:00:09", g.pairs)
        self.assertIn("AA:00:00:00:00:09", g.snapshot("host")["unknown_buzzers"])
        g.handle("pair_mode", {"on": True})
        g.radio_event({"ev": "pair_req", "n": 10, "mac": "AA:00:00:00:00:09", "bid": 0})
        self.assertIn("AA:00:00:00:00:09", g.pairs)

    def test_unknown_mac_presses_are_ignored(self):
        g, _ = make_game(1, start=True)
        g.radio_event({"ev": "press", "n": 5, "bid": 1, "mac": "FF:FF:FF:FF:FF:FF", "round": g.mode.round_id,
                       "btn": "dome", "t_us": 1, "press_no": 1})
        self.assertEqual(g.mode.state, "open")

    def test_repeated_press_is_ignored(self):
        g, clock = make_game(2, start=True, wrong_answer="reopen_all", decision_window_ms=0)
        rnd = g.mode.round_id
        press(g, 1, t_us=100, press_no=1)
        g.handle("judge_wrong")
        # the same press again (radio restart lost the confirmation) must not count in the new round
        g.radio_event({"ev": "press", "n": 99, "bid": 1, "mac": mac(1), "round": rnd, "btn": "dome",
                       "t_us": 100, "press_no": 1})
        self.assertEqual(g.mode.state, "open")

    def test_press_without_time_uses_arrival_and_rearms(self):
        g, clock = make_game(3, start=True)
        old_round = g.mode.round_id
        g.take_outbox()
        clock.advance(1.0)
        press(g, 2, t_us=None)                    # radio restarted mid-round: no time
        arms = [c for c in g.take_outbox() if c["cmd"] == "arm"]
        self.assertEqual(len(arms), 1)
        self.assertNotEqual(arms[0]["round"], old_round)
        # a press in the old round with a real time earlier than the arrival still wins
        press(g, 3, t_us=500_000, rnd=old_round)  # pressed at +0.5 s, before player 2 arrived at +1.0 s
        clock.advance(0.05); g.tick()
        self.assertEqual(g.mode.winner, 3)

    def test_radio_restart_rearms_with_new_round(self):
        g, _ = make_game(2, start=True)
        old = g.mode.round_id
        g.take_outbox()
        g.radio_event({"ev": "hello", "role": "hub_radio", "proto": 1, "boot": "b1", "new_boot": True})
        out = g.take_outbox()
        names = [c["cmd"] for c in out]
        self.assertIn("list", names)
        self.assertEqual(names.count("assign"), 2)
        arm = [c for c in out if c["cmd"] == "arm"][0]
        self.assertNotEqual(arm["round"], old)

    def test_radio_lost_and_back(self):
        g, clock = make_game(1)
        g.radio_event({"ev": "hb", "n": 3})
        self.assertTrue(g.snapshot("show")["radio"]["connected"])
        clock.advance(3.5); g.tick()
        snap = g.snapshot("show")["radio"]
        self.assertFalse(snap["connected"])
        self.assertEqual(snap["error"], "no heartbeat")
        g.radio_event({"ev": "hb", "n": 4})
        self.assertTrue(g.snapshot("show")["radio"]["connected"])
        g.radio_event({"ev": "link_down", "error": "serial port closed"})
        self.assertFalse(g.snapshot("show")["radio"]["connected"])

    def test_buzzer_lost_back_and_status(self):
        g, clock = make_game(2)
        g.radio_event({"ev": "status", "n": 1, "bid": 2, "mac": mac(2), "bat_pct": 41, "bat_mv": 3700, "rssi": -70})
        g.radio_event({"ev": "buzzer_lost", "n": 2, "bid": 2, "mac": mac(2), "last_seen_ms": 6000})
        p = {d["id"]: d for d in g.snapshot("show")["players"]}
        self.assertFalse(p[2]["connected"])
        self.assertEqual(p[2]["battery"], 41)
        g.radio_event({"ev": "buzzer_back", "n": 3, "bid": 2, "mac": mac(2)})
        self.assertTrue({d["id"]: d for d in g.snapshot("show")["players"]}[2]["connected"])
        clock.advance(16); g.tick()           # nothing heard for longer than the Pi's own timeout
        self.assertFalse(all(d["connected"] for d in g.snapshot("show")["players"]))

    def test_fixed_numbers_join_mode(self):
        g = Game(clock=FakeClock())
        g.set_pairs({mac(4): 4})
        g.load_quiz(sample_quiz(join_mode="fixed_numbers"))
        g.radio_event({"ev": "status", "n": 1, "bid": 4, "mac": mac(4), "bat_pct": 80})
        self.assertEqual(g.players[4].name, "Player 4")

    def test_late_press_waits_for_host(self):
        g, _ = make_game(1, start=True)
        g.set_pairs({**g.pairs, mac(9): 9})
        press(g, 9, rnd=0, t_us=None)
        self.assertEqual(g.snapshot("host")["join_waiting"], [9])
        g.handle("add_player", {"player": 9})
        self.assertIn(9, g.players)

    def test_unknown_events_and_fields_are_ignored(self):
        g, _ = make_game(1)
        v = g.version
        g.radio_event({"ev": "log", "level": "info", "msg": "x"})
        g.radio_event({"ev": "something_new", "n": 50})
        g.radio_event({"ev": "status", "n": 51, "bid": 1, "mac": mac(1), "bat_pct": 50, "brand_new": [1]})
        self.assertGreaterEqual(g.version, v)


def resets(out):
    """The `led` commands in `out` that put every light back to auto (Game.reset_lights)."""
    return [c for c in out if c["cmd"] == "led" and c["to"] == "all"
            and all(l.get("fx") == "auto" for l in c["leds"])]


class LightsTest(unittest.TestCase):
    def test_led_table(self):
        # the buzzer light layout lives in ONE table (engine.LED), copied from PROTOCOL.md A4.2; this pins it
        from gsb_hub import engine
        self.assertEqual(engine.LED, {"dome": 0, "band": 1, "A": 2, "B": 3, "C": 4, "D": 5})
        self.assertEqual(engine.LED_COUNT, 6)
        self.assertEqual(sorted(engine.LED.values()), list(range(engine.LED_COUNT)))
        g, _ = make_game(1)
        g.reset_lights()
        self.assertEqual([l["i"] for l in resets(g.take_outbox())[0]["leds"]], ["dome", "band", "A", "B", "C", "D"])

    def test_commands_use_light_names(self):
        # PROTOCOL.md A4.2: send names, never chain numbers (button A is light 2, not 1)
        from gsb_hub import engine
        g, clock = make_game(2, start=True)
        press(g, 1, t_us=1000)
        clock.advance(0.05); g.tick()
        g.handle("judge_right")
        g.handle("goto", {"round": 1, "question": 0})          # a choice question arms A-D
        for c in g.take_outbox():
            for l in c.get("leds", []):
                self.assertIn(l["i"], engine.LED, c)
                self.assertIsInstance(l["i"], str, c)

    def test_lights_reset_on_every_phase_without_an_arm(self):
        g, clock = make_game(1)
        seen = []
        for _ in range(12):
            try:
                g.handle("next")
            except CommandError:
                break
            out = g.take_outbox()
            armed = any(c["cmd"] == "arm" for c in out)
            seen.append((g.phase, len(resets(out)), armed))
        for phase, n, armed in seen:
            if phase in ("scores", "finished"):
                self.assertEqual(n, 1, seen)
            elif phase == "question":
                self.assertEqual((n, armed), (0, True), seen)     # the arm resets the lights itself
        self.assertEqual(seen[-1][0], "finished")
        for cmd in ("lobby", "new_game"):
            g.handle(cmd)
            self.assertEqual(len(resets(g.take_outbox())), 1, cmd)

    def test_question_not_armed_yet_resets_lights(self):
        g, _ = make_game(1, buzz_opens="host")
        g.handle("start")
        out = g.take_outbox()
        self.assertFalse(any(c["cmd"] == "arm" for c in out))
        self.assertEqual(len(resets(out)), 1)

    def test_skip_and_show_scores_reset(self):
        g, _ = make_game(1, scoreboard_when="on_command", start=True)
        g.take_outbox()
        g.handle("skip")
        g.take_outbox()
        g.handle("show_scores")
        self.assertEqual(g.phase, "scores")
        self.assertEqual(len(resets(g.take_outbox())), 1)

    def test_load_quiz_resets(self):
        g = Game(clock=FakeClock())
        g.load_quiz(sample_quiz())
        self.assertEqual(len(resets(g.take_outbox())), 1)


class DeliveryTest(unittest.TestCase):
    def test_cut_missing_list_shows_the_rest_as_a_count(self):
        g, _ = make_game(2)
        g.radio_event({"ev": "delivery", "n": 7, "id": 3, "acked": [1], "missing": [2], "missing_more": 14})
        snap = g.snapshot("host")
        self.assertEqual((snap["not_confirmed"], snap["not_confirmed_more"]), ([2], 14))
        g.radio_event({"ev": "delivery", "n": 8, "id": 4, "acked": [1, 2], "missing": []})
        snap = g.snapshot("host")
        self.assertEqual((snap["not_confirmed"], snap["not_confirmed_more"]), ([], 0))
        g.radio_event({"ev": "delivery", "n": 9, "id": 5, "acked": [], "missing": [], "missing_more": "x"})
        self.assertEqual(g.snapshot("host")["not_confirmed_more"], 0)   # junk count is ignored
        self.assertNotIn("not_confirmed_more", g.snapshot("show"))

    def test_radio_restart_restarts_round0_press_numbers(self):
        g, _ = make_game(1, start=True)
        g.set_pairs({**g.pairs, mac(9): 9})
        press(g, 9, rnd=0, t_us=None, press_no=1)
        self.assertEqual(g.snapshot("host")["join_waiting"], [9])
        g.join_waiting.clear()
        g.radio_event({"ev": "hello", "role": "hub_radio", "proto": 1, "boot": "b2", "new_boot": True})
        press(g, 9, rnd=0, t_us=None, press_no=1)      # the radio counts from 1 again: not a repeat
        self.assertEqual(g.snapshot("host")["join_waiting"], [9])


class SaveTest(unittest.TestCase):
    def test_save_and_restore_after_power_cut(self):
        g, clock = make_game(2, start=True)
        g.handle("rename_player", {"player": 1, "name": "Anna"})
        press(g, 1, t_us=1)
        clock.advance(0.05); g.tick()
        g.handle("judge_right")
        g.handle("next")                          # question b2 running when the power goes
        data = json.loads(json.dumps(g.save_data()))
        self.assertEqual(data["resume_pos"], [0, 1])

        g2 = Game(clock=FakeClock())
        g2.set_pairs(g.pairs)
        g2.load_quiz(sample_quiz())
        g2.restore(data)
        self.assertEqual(g2.phase, "scores")
        self.assertEqual(g2.players[1].name, "Anna")
        self.assertEqual(scores(g2), {1: 1000, 2: 0})
        g2.handle("next")
        self.assertEqual((g2.phase, g2.pos), ("question", (0, 1)))   # the interrupted question again


if __name__ == "__main__":
    unittest.main()

import threading
import time
import unittest

import helpers  # noqa: F401  (sets the import path)

from gsb_hub import radio
from gsb_hub.fakeradio import FakeRadio


class Collector:
    def __init__(self):
        self.lock = threading.Lock()
        self.events = []

    def __call__(self, ev):
        with self.lock:
            self.events.append(ev)

    def kinds(self, kind):
        with self.lock:
            return [e for e in self.events if e.get("ev") == kind]

    def wait(self, pred, timeout=4.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if pred(self.events):
                    return True
            time.sleep(0.01)
        return False


class RadioLinkTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeRadio(hb_s=0.2, status_s=0).start()
        self.fake.add_buzzer("24:6F:28:00:00:01", bid=1)
        self.got = Collector()
        self.link = radio.RadioLink(f"tcp:127.0.0.1:{self.fake.port}", self.got)
        self.link.start()
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "hello" for e in evs)))
        self.assertTrue(self.fake.wait_for(lambda f: f.synced))

    def tearDown(self):
        self.link.stop()
        self.fake.stop()

    def test_handshake_skips_boot_garbage_and_syncs(self):
        hello = self.got.kinds("hello")[0]
        self.assertTrue(hello["new_boot"])
        sync = self.fake.commands("sync")[0]
        self.assertEqual((sync["after"], sync["boot"]), (0, ""))
        self.assertTrue(self.fake.commands("config"))
        self.assertTrue(all(isinstance(c.get("id"), int) for c in self.fake.received))

    def test_events_pass_through_with_numbers(self):
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "press" for e in evs)))
        p = self.got.kinds("press")[0]
        self.assertEqual((p["bid"], p["round"], p["t_us"], p["press_no"]), (1, 0, None, 1))

    def test_unplug_replays_missed_events_once(self):
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "press"]) == 1))
        self.fake.unplug()
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "link_down" for e in evs)))
        self.fake.press(1)          # happens while the cable is out
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "press"]) == 3, timeout=6))
        time.sleep(0.3)
        presses = self.got.kinds("press")
        self.assertEqual([p["press_no"] for p in presses], [1, 2, 3])
        hellos = self.got.kinds("hello")
        self.assertFalse(hellos[-1]["new_boot"])
        sync = self.fake.commands("sync")[-1]
        self.assertEqual(sync["boot"], self.fake.boot)
        self.assertGreater(sync["after"], 0)

    def test_heartbeats_keep_flowing_after_numbered_events(self):
        # hb carries the LAST event number; it must not be dropped as a replay (was: "radio lost" after a press)
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "press" for e in evs)))
        with self.got.lock:
            before = len([e for e in self.got.events if e["ev"] == "hb"])
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "hb"]) >= before + 3))

    def test_radio_restart_is_a_new_boot(self):
        self.fake.restart()
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "hello"]) == 2))
        self.assertTrue(self.got.kinds("hello")[-1]["new_boot"])
        self.assertTrue(self.fake.wait_for(lambda f: f.synced))
        self.fake.press(1)          # n starts at 1 again and must not be taken for a repeat
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "press" for e in evs)))

    def test_commands_get_ids_and_ok(self):
        cid = self.link.send({"cmd": "arm", "round": 5, "mode": "buzz", "feedback": "flash", "to": "all"})
        self.assertIsInstance(cid, int)
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "ok" and e["id"] == cid for e in evs)))
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "delivery" and e["id"] == cid for e in evs)))
        self.assertIsNone(self.link.send({"cmd": "led", "to": "all", "leds": ["x" * 600]}))   # too long

    def test_unknown_command_is_reported(self):
        cid = self.link.send({"cmd": "dance"})
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "err" and e["id"] == cid for e in evs)))
        self.assertEqual(self.link.errors[-1]["code"], "unknown_cmd")

    def _delivery_for(self, cid):
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "delivery" and e["id"] == cid for e in evs)))
        return [e for e in self.got.kinds("delivery") if e["id"] == cid][0]

    def test_busy_command_is_sent_once_more(self):
        self.fake.busy_next = 1
        cid = self.link.send({"cmd": "led", "to": [1], "leds": [{"i": 0, "fx": "auto"}]})
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "err" and e["id"] == cid for e in evs)))
        self.assertEqual(self.link.errors[-1]["code"], "busy")
        self.assertTrue(self.fake.wait_for(lambda f: len(f.commands("led")) == 2))
        again = self.fake.commands("led")[1]
        self.assertNotEqual(again["id"], cid)
        self.assertEqual(again["to"], [1])
        self._delivery_for(again["id"])

    def test_busy_resend_happens_only_once(self):
        self.fake.busy_next = 5
        self.link.send({"cmd": "led", "to": "all", "leds": [{"i": 0, "fx": "auto"}]})
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "err"]) == 2))
        time.sleep(0.6)
        self.assertEqual(len(self.fake.commands("led")), 2)

    def test_assign_unknown_mac_is_reported_missing_not_an_error(self):
        cid = self.link.send({"cmd": "assign", "mac": "24:6F:28:00:00:77", "bid": 7, "color": "#FF0000"})
        self.assertEqual(self._delivery_for(cid)["missing"], [7])
        self.assertFalse(self.got.kinds("err"))
        cid = self.link.send({"cmd": "assign", "mac": "24:6F:28:00:00:01", "bid": 1, "color": "#00FF00"})
        self.assertEqual(self._delivery_for(cid)["acked"], [1])
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "assigned" for e in evs)))

    def test_arm_with_a_list_disarms_the_others(self):
        self.fake.add_buzzer("24:6F:28:00:00:02", bid=2)
        self._delivery_for(self.link.send({"cmd": "arm", "round": 5, "mode": "buzz", "feedback": "flash", "to": "all"}))
        self.link.send({"cmd": "led", "to": [2], "leds": [{"i": 0, "c": "#FF0000", "fx": "solid"}]})
        self.assertTrue(self.fake.wait_for(lambda f: f.buzzer(2).leds))
        self._delivery_for(self.link.send({"cmd": "arm", "round": 6, "mode": "buzz", "feedback": "flash", "to": [1]}))
        self.assertEqual((self.fake.buzzer(1).round, self.fake.buzzer(2).round), (6, 0))
        self.assertEqual(self.fake.buzzer(2).leds, {})
        ev = self.fake.press(2)
        self.assertEqual((ev["round"], ev["t_us"]), (0, None))
        d = self._delivery_for(self.link.send({"cmd": "arm", "round": 7, "mode": "buzz", "feedback": "flash", "to": []}))
        self.assertEqual((d["acked"], d["missing"]), ([], []))
        self.assertEqual(self.fake.buzzer(1).round, 0)

    def test_led_auto_clears_the_stored_light(self):
        self.link.send({"cmd": "led", "to": "all", "leds": [{"i": 0, "c": "#FF0000", "fx": "blink", "ms": 250}]})
        self.assertTrue(self.fake.wait_for(lambda f: 0 in f.buzzer(1).leds))
        self.link.send({"cmd": "led", "to": "all", "leds": [{"i": 0, "fx": "auto"}]})
        self.assertTrue(self.fake.wait_for(lambda f: not f.buzzer(1).leds))

    def test_lights_by_name_and_the_band_follows_the_dome(self):
        self.fake.request_pair(1)
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "pair_req" for e in evs)))
        self.assertEqual(self.got.kinds("pair_req")[0]["leds"], 6)
        self.link.send({"cmd": "led", "to": [1], "leds": [{"i": "dome", "c": "#FF0000", "fx": "blink", "ms": 250}]})
        self.assertTrue(self.fake.wait_for(lambda f: f.shown(1, "dome")))
        self.assertEqual(self.fake.shown(1, "band")["c"], "#FF0000")            # copies the thumb button
        self.link.send({"cmd": "arm", "round": 3, "mode": "choice", "feedback": "hold", "to": "all",
                        "leds": [{"i": "A", "c": "#FF8000"}]})
        self.assertTrue(self.fake.wait_for(lambda f: f.buzzer(1).round == 3))
        self.assertEqual(self.fake.buzzer(1).leds, {2: {"i": 2, "c": "#FF8000"}})  # button A is light 2
        self.assertIsNone(self.fake.shown(1, "band"))
        cid = self.link.send({"cmd": "led", "to": [1], "leds": [{"i": "nose", "fx": "auto"}]})
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "err" and e["id"] == cid for e in evs)))
        self.assertEqual(self.link.errors[-1]["code"], "bad_args")

    def test_round0_press_numbers_restart_after_a_radio_restart(self):
        self.fake.press(1)
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "press"]) == 2))
        self.fake.restart()
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "hello"]) == 2))
        self.assertTrue(self.fake.wait_for(lambda f: f.synced))
        self.fake.press(1)
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "press"]) == 3))
        self.assertEqual([p["press_no"] for p in self.got.kinds("press")], [1, 2, 1])

    def test_long_delivery_lists_are_cut_with_a_count(self):
        self.fake.more_limit = 2
        cid = self.link.send({"cmd": "led", "to": [1, 11, 12, 13, 14], "leds": [{"i": 0, "fx": "auto"}]})
        d = self._delivery_for(cid)
        self.assertEqual((d["acked"], d["missing"], d["missing_more"]), ([1], [11, 12], 2))
        self.assertNotIn("acked_more", d)

    def test_heartbeat_timeout_reconnects(self):
        self.fake.silent = True
        self.assertTrue(self.got.wait(lambda evs: any(e["ev"] == "link_down" and "heartbeat" in e["error"]
                                                       for e in evs), timeout=6))
        self.fake.silent = False
        self.assertTrue(self.got.wait(lambda evs: len([e for e in evs if e["ev"] == "hello"]) >= 2, timeout=6))


@unittest.skipUnless(hasattr(__import__("os"), "openpty") and __import__("sys").platform.startswith("linux"),
                     "needs Linux (runs in WSL / on the Pi)")
class SerialPtyTest(unittest.TestCase):
    """The real termios serial transport, against a pseudo-terminal playing the radio."""

    def test_serial_link_over_pty(self):
        import json
        import os
        master, slave = os.openpty()
        path = os.ttyname(slave)
        got = Collector()
        link = radio.RadioLink(f"serial:{path}", got)
        try:
            link.start()
            end = time.monotonic() + 3       # opening the port flushes old input: wait until it is open
            while link.tr is None and time.monotonic() < end:
                time.sleep(0.01)
            time.sleep(0.05)
            os.write(master, b"\x00ets Jun  8 2016\r\n")
            os.write(master, (json.dumps({"ev": "hello", "role": "hub_radio", "proto": 1, "boot": "abcd0001",
                                          "n": 0}) + "\r\n").encode())
            self.assertTrue(got.wait(lambda evs: any(e["ev"] == "hello" for e in evs)))
            buf = b""
            end = time.monotonic() + 3
            while b'"cmd":"config"' not in buf and time.monotonic() < end:
                buf += os.read(master, 4096)
            self.assertIn(b'"cmd":"sync"', buf)
            os.write(master, b'{"ev":"press","n":1,"bid":2,"mac":"AA:BB:CC:DD:EE:02","round":0,"btn":"dome",'
                             b'"t_us":null,"press_no":1,"rssi":-50}\n')
            self.assertTrue(got.wait(lambda evs: any(e["ev"] == "press" for e in evs)))
        finally:
            link.stop()
            os.close(master)
            try:
                os.close(slave)
            except OSError:
                pass


class DecodeTest(unittest.TestCase):
    def test_decode_skips_junk(self):
        for junk in (b"", b"ets Jun  8 2016", b"\xff\xfe", b"[1,2]", b'{"cmd":"x"}', b'{"ev":5}'):
            self.assertIsNone(radio.decode(junk))
        self.assertEqual(radio.decode(b'{"ev":"hb","n":1}')["ev"], "hb")

    def test_bad_spec(self):
        with self.assertRaises(ValueError):
            radio.RadioLink("bluetooth:x", lambda ev: None)

    def test_serial_needs_linux_or_reports_clearly(self):
        try:
            import termios  # noqa: F401
            self.skipTest("termios exists here (Linux): the real port is checked on the Pi")
        except ImportError:
            with self.assertRaises(radio.TransportError):
                radio.SerialTransport("COM99")


if __name__ == "__main__":
    unittest.main()

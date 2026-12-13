"""Finding the hub radio's USB port (CP2102 or CH340, decided by the hello role) and the range (signal) test with
rssi_min / rssi_avg: port order from a fake /sys + /dev tree, the auto link against fake serial ports, the engine,
the whole hub over the fake radio, and the host page's range card in headless Edge (skipped without a browser).
Test data only, temp folders, fake password, no window, no sound."""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest

import helpers
from helpers import FAKE_PASSWORD, TempDir, make_game, write_quiz

from gsb_hub import radio
from gsb_hub.auth import HostAuth
from gsb_hub.commands import CommandError
from gsb_hub.fakeradio import FakeRadio
from gsb_hub.hub import Hub
from gsb_hub.web import serve

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "tools"))
from show_screens import Shooter, find_browser  # noqa: E402


# ---------------------------------------------------------------- port order
class PortOrderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir("gsb_radio_ports_")
        self.root = self.tmp.path
        os.makedirs(os.path.join(self.root, "dev"))

    def tearDown(self):
        self.tmp.cleanup()

    def tty(self, name, vendor=None, depth=0):
        """A fake /dev/<name>; vendor goes into sysfs `depth` folders above .../device (real sysfs: 1-2)."""
        open(os.path.join(self.root, "dev", name), "w").close()
        if vendor is None:
            return os.path.join(self.root, "dev", name)
        dev = os.path.join(self.root, "sys", "class", "tty", name, "device")
        os.makedirs(dev)
        where = dev
        for _ in range(depth):
            where = os.path.dirname(where)
        with open(os.path.join(where, "idVendor"), "w") as f:
            f.write(vendor + "\n")
        return os.path.join(self.root, "dev", name)

    def test_both_chips_are_candidates_cp2102_first(self):
        ch = self.tty("ttyUSB0", "1a86", depth=1)       # CH340 (buzzer board or a WROOM-32U hub radio)
        cp = self.tty("ttyUSB1", "10c4")                # CP2102 (NodeMCU hub radio)
        acm = self.tty("ttyACM0")                       # unknown chip
        self.assertEqual(dict(radio.list_ports(self.root)), {ch: "CH34x", cp: "CP210x", acm: "other"})
        self.assertEqual(radio.candidate_ports(self.root), [cp, ch, acm])

    def test_last_radio_port_is_tried_first(self):
        ch = self.tty("ttyUSB0", "1a86")
        cp = self.tty("ttyUSB1", "10c4")
        self.assertEqual(radio.candidate_ports(self.root, prefer=ch), [ch, cp])
        self.assertEqual(radio.candidate_ports(self.root, prefer="/dev/gone"), [cp, ch])

    def test_only_ch340_ports(self):
        a = self.tty("ttyUSB0", "1a86")
        b = self.tty("ttyUSB1", "1a86")
        self.assertEqual(radio.candidate_ports(self.root), [a, b])     # all tried; the hello role decides

    def test_by_id_names_when_sysfs_has_no_vendor(self):
        ch = self.tty("ttyUSB0")
        by_id = os.path.join(self.root, "dev", "serial", "by-id")
        os.makedirs(by_id)
        try:
            os.symlink(ch, os.path.join(by_id, "usb-1a86_USB_Serial-if00-port0"))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here (Windows without the right): by-id names are checked on Linux")
        self.assertEqual(radio.list_ports(self.root), [(ch, "CH34x")])

    def test_no_ports(self):
        self.assertEqual(radio.candidate_ports(self.root), [])


# ---------------------------------------------------------------- auto link against fake serial ports
class FakeSerial(radio.Transport):
    """Stands in for SerialTransport. kind: 'silent' (a buzzer: no hello), 'other' (hello of another role),
    'radio' (hello role hub_radio, then heartbeats until unplugged)."""
    ports = {}          # path -> kind
    opened = []
    written = {}
    unplug = set()

    def __init__(self, path):
        self.path, self.name = path, f"serial:{path}"
        self.kind = self.ports[path]
        self.sent_hello = False
        FakeSerial.opened.append(path)

    def read_chunk(self, timeout):
        time.sleep(0.01)
        if self.path in FakeSerial.unplug:
            FakeSerial.unplug.discard(self.path)
            raise radio.TransportError("serial port closed (unplugged?)")
        if self.kind == "silent":
            return b""
        if not self.sent_hello:
            self.sent_hello = True
            role = "hub_radio" if self.kind == "radio" else "buzzer"
            return (json.dumps({"ev": "hello", "role": role, "proto": 1, "fw": "t", "boot": "b1", "n": 0}) + "\n").encode()
        return b'{"ev":"hb","n":0}\n'

    def write(self, data):
        FakeSerial.written.setdefault(self.path, []).append(data)


class AutoPortTest(unittest.TestCase):
    def setUp(self):
        self.saved = (radio.SerialTransport, radio.list_ports, radio.HELLO_WAIT_S, radio.RETRY_S)
        radio.SerialTransport = FakeSerial
        radio.HELLO_WAIT_S = 0.1
        radio.RETRY_S = 0.05
        FakeSerial.opened, FakeSerial.written, FakeSerial.unplug = [], {}, set()
        self.events = []
        self.lock = threading.Lock()

    def tearDown(self):
        self.link.stop()
        radio.SerialTransport, radio.list_ports, radio.HELLO_WAIT_S, radio.RETRY_S = self.saved

    def on_event(self, ev):
        with self.lock:
            self.events.append(ev)

    def hellos(self):
        with self.lock:
            return [e for e in self.events if e["ev"] == "hello"]

    def wait(self, pred, timeout=4.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if pred():
                return True
            time.sleep(0.01)
        return False

    def test_ch340_radio_is_found_by_its_hello_role(self):
        FakeSerial.ports = {"/dev/ttyUSB0": "silent", "/dev/ttyUSB1": "radio", "/dev/ttyUSB2": "other"}
        radio.list_ports = lambda root="/": [("/dev/ttyUSB0", "CH34x"), ("/dev/ttyUSB1", "CH34x"),
                                             ("/dev/ttyUSB2", "other")]
        self.link = radio.RadioLink("auto", self.on_event)
        self.link.start()
        self.assertTrue(self.wait(lambda: self.hellos()))
        self.assertEqual(FakeSerial.opened[:2], ["/dev/ttyUSB0", "/dev/ttyUSB1"])   # the silent buzzer was skipped
        self.assertIn(b'"cmd":"info"', b"".join(FakeSerial.written["/dev/ttyUSB0"]))
        self.assertEqual(self.hellos()[0]["port"], "/dev/ttyUSB1")
        self.assertEqual(self.link.port, "/dev/ttyUSB1")
        self.assertTrue(self.link.connected)
        # unplugged: the other ports are tried (wrong role refused), then the radio's port comes first again
        FakeSerial.unplug.add("/dev/ttyUSB1")
        self.assertTrue(self.wait(lambda: len(self.hellos()) >= 2))
        after = FakeSerial.opened[2:]
        self.assertEqual(after[:2], ["/dev/ttyUSB2", "/dev/ttyUSB1"])
        with self.lock:
            errors = [e.get("error", "") for e in self.events if e["ev"] == "link_down"]
        self.assertTrue(any("not the hub radio" in e for e in errors), errors)
        self.assertTrue(any("no hello" in e for e in errors), errors)

    def test_cp2102_radio_beside_a_ch340_buzzer(self):
        FakeSerial.ports = {"/dev/ttyUSB0": "silent", "/dev/ttyUSB1": "radio"}
        radio.list_ports = lambda root="/": [("/dev/ttyUSB0", "CH34x"), ("/dev/ttyUSB1", "CP210x")]
        self.link = radio.RadioLink("auto", self.on_event)
        self.link.start()
        self.assertTrue(self.wait(lambda: self.hellos()))
        self.assertEqual(FakeSerial.opened[0], "/dev/ttyUSB1")     # CP2102 first: the buzzer isn't even opened
        self.assertEqual(self.hellos()[0]["port"], "/dev/ttyUSB1")


# ---------------------------------------------------------------- engine
class RangeEngineTest(unittest.TestCase):
    def setUp(self):
        self.g, self.clock = make_game(players=3)

    def report(self, bid=1, **kw):
        self.ev_n = getattr(self, "ev_n", 100) + 1
        ev = {"ev": "range", "n": self.ev_n, "bid": bid, "rssi": -60, "rssi_b": -62, "loss_pct": 5}
        ev.update(kw)
        self.g.radio_event(ev)

    def test_start_reports_and_summary(self):
        self.g.handle("range_test", {"buzzer": 2})
        self.assertEqual(self.g.take_outbox(), [{"cmd": "range_test", "bid": 2, "s": 30}])
        rt = self.g.snapshot("host")["range_test"]
        self.assertEqual((rt["buzzer"], rt["running"], rt["s_left"], rt["last"]), (2, True, 30, None))
        self.report(2, rssi_min=-70, rssi_avg=-64)
        self.report(2, rssi_min=-74, rssi_avg=-66, loss_pct=15)
        self.report(3, rssi_min=-99, rssi_avg=-99)                      # another buzzer: ignored
        rt = self.g.snapshot("host")["range_test"]
        self.assertEqual(rt["last"], {"rssi": -60, "rssi_b": -62, "loss_pct": 15, "rssi_min": -74, "rssi_avg": -66})
        self.assertEqual((rt["reports"], rt["worst_min"], rt["avg"], rt["loss_avg"]), (2, -74, -65, 10))
        self.assertEqual(rt["history"], [-64, -66])
        self.assertTrue(rt["has_min_avg"])
        self.assertNotIn("range_test", self.g.snapshot("show"))

    def test_second_without_answer_and_older_firmware(self):
        self.g.handle("range_test", {"buzzer": 1, "seconds": 5})
        self.report(1, rssi_min=None, rssi_avg=None, loss_pct=100)      # nothing came back this second
        last = self.g.snapshot("host")["range_test"]["last"]
        self.assertEqual((last["rssi"], last["rssi_b"], last["rssi_min"], last["loss_pct"]), (None, None, None, 100))
        self.g.handle("range_test", {"buzzer": 1})
        self.report(1)                                                    # older radio: no rssi_min / rssi_avg keys
        rt = self.g.snapshot("host")["range_test"]
        self.assertFalse(rt["has_min_avg"])
        self.assertEqual((rt["last"]["rssi"], rt["avg"], rt["worst_min"]), (-60, None, None))

    def test_stop_end_and_limits(self):
        self.g.handle("range_test", {"buzzer": 1, "seconds": 500})
        self.assertEqual(self.g.take_outbox()[-1]["s"], 120)
        self.g.handle("range_test", {"buzzer": 2})                       # another buzzer: the first is stopped
        self.assertEqual(self.g.take_outbox(), [{"cmd": "range_test", "bid": 1, "s": 0},
                                                {"cmd": "range_test", "bid": 2, "s": 30}])
        self.g.handle("range_test", {"buzzer": 2, "seconds": 0})
        self.assertEqual(self.g.take_outbox(), [{"cmd": "range_test", "bid": 2, "s": 0}])
        self.assertFalse(self.g.snapshot("host")["range_test"]["running"])
        with self.assertRaises(CommandError):
            self.g.handle("range_test", {"buzzer": 9})                   # not paired
        self.g.handle("range_test", {"buzzer": 3, "seconds": 3})
        self.clock.advance(3.5)
        self.g.tick()
        self.assertTrue(self.g.snapshot("host")["range_test"]["running"])   # the last report may still come
        self.clock.advance(2)
        self.g.tick()
        self.assertFalse(self.g.snapshot("host")["range_test"]["running"])

    def test_not_during_a_question_and_stopped_when_one_starts(self):
        self.g.handle("range_test", {"buzzer": 1})
        self.g.take_outbox()
        self.g.handle("start")
        self.g.tick()
        self.assertIn({"cmd": "range_test", "bid": 1, "s": 0}, self.g.take_outbox())
        self.assertFalse(self.g.snapshot("host")["range_test"]["running"])
        with self.assertRaises(CommandError):
            self.g.handle("range_test", {"buzzer": 1})

    def test_radio_restart_ends_the_test_and_port_is_host_only(self):
        self.g.handle("range_test", {"buzzer": 1})
        self.g.radio_event({"ev": "hello", "role": "hub_radio", "fw": "t", "boot": "b9", "new_boot": True,
                            "port": "/dev/ttyUSB0"})
        self.assertFalse(self.g.snapshot("host")["range_test"]["running"])
        self.assertEqual(self.g.snapshot("host")["radio"]["port"], "/dev/ttyUSB0")
        self.assertNotIn("port", self.g.snapshot("show")["radio"])


# ---------------------------------------------------------------- whole hub over the fake radio (+ host page)
MAC = helpers.mac(1)


class RangeOverFakeRadioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir("gsb_range_hub_")
        write_quiz(self.tmp.path)
        os.makedirs(os.path.join(self.tmp.path, "config"), exist_ok=True)
        with open(os.path.join(self.tmp.path, "config", "buzzers.json"), "w", encoding="utf-8") as f:
            json.dump({"pairs": {MAC: 1}}, f)
        self.fake = FakeRadio(hb_s=0.2, status_s=0).start()
        self.fake.add_buzzer(MAC, bid=1)
        self.fake.range_every_s = 0.15
        self.hub = Hub(self.tmp.path, f"tcp:127.0.0.1:{self.fake.port}")
        self.hub.start()
        self.wait(lambda s: s["radio"]["connected"])

    def tearDown(self):
        self.hub.stop()
        self.fake.stop()
        self.tmp.cleanup()

    def wait(self, pred, timeout=5.0):
        end = time.monotonic() + timeout
        s = None
        while time.monotonic() < end:
            s = self.hub.snapshot("host")
            if pred(s):
                return s
            time.sleep(0.02)
        self.fail("state never matched: " + json.dumps(s.get("range_test") if s else None))

    def test_min_and_avg_reach_the_host_state(self):
        self.assertIsNone(self.hub.snapshot("host")["radio"]["port"])       # fake radio over TCP: no serial port
        self.hub.command("range_test", {"buzzer": 1, "seconds": 2})
        self.assertTrue(self.fake.wait_for(lambda f: f.commands("range_test")))
        self.assertEqual({k: v for k, v in self.fake.commands("range_test")[0].items() if k != "id"},
                         {"cmd": "range_test", "bid": 1, "s": 2})
        s = self.wait(lambda s: s["range_test"]["reports"] >= 2)
        self.assertEqual((s["range_test"]["last"]["rssi_min"], s["range_test"]["last"]["rssi_avg"]), (-64, -60))
        self.assertEqual((s["range_test"]["worst_min"], s["range_test"]["avg"]), (-64, -60))
        self.hub.command("range_test", {"buzzer": 1, "seconds": 0})
        self.assertTrue(self.fake.wait_for(lambda f: f.range is None))

    def test_older_radio_firmware_without_min_avg(self):
        self.fake.range_min_avg = False
        self.hub.command("range_test", {"buzzer": 1, "seconds": 2})
        s = self.wait(lambda s: s["range_test"]["reports"] >= 1)
        self.assertFalse(s["range_test"]["has_min_avg"])
        self.assertEqual(s["range_test"]["last"]["rssi"], -58)

    @unittest.skipUnless(find_browser(), "needs Edge or Chrome (Windows PC)")
    def test_host_page_shows_min_and_avg(self):
        self.hub.command("load_quiz", {"quiz_id": "test-quiz"})
        self.fake.range_rssi = -80                                   # weak: average -82, lowest -86
        self.hub.command("range_test", {"buzzer": 1, "seconds": 5})
        self.wait(lambda s: s["range_test"]["reports"] >= 2 and s["buzzers"])
        auth = HostAuth(os.path.join(self.tmp.path, "config"))
        auth.set_password(FAKE_PASSWORD)
        srv = serve(self.hub, auth, "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_range_dom_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], self.tmp.path, profile)
            dom = sh.dump("/host/?test=1&once=1", budget=6000)
            if not dom.strip() and sys.platform.startswith("linux"):
                self.skipTest("headless browser gave no page on this Linux machine")
            self.assertIn('id="range-card"', dom, dom[:800])
            def val(i):
                m = re.search(rf'id="{i}">(.*?)</div>', dom, re.S)
                return re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else None
            self.assertEqual(val("rt-avg"), "-82 dBm")
            self.assertEqual(val("rt-min"), "-86 dBm")
            self.assertEqual(val("rt-b"), "-82 dBm")
            self.assertEqual(val("rt-loss"), "5 %")
            self.assertEqual(val("rt-word"), "Weak")
            self.assertIn("lowest -86 dBm", dom)
            self.assertIn('data-cmd="range_test"', dom)
        finally:
            srv.shutdown()
            srv.server_close()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

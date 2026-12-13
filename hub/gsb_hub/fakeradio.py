"""Fake hub radio for PC tests: a TCP server that speaks PROTOCOL.md part A like the real ESP32 does.

It simulates buzzers (pairing, presses with corrected times, press_no, battery status, dropouts), the
numbered event ring buffer with sync/replay, radio restarts (new boot, presses with t_us null), USB unplug
(connection closed, events kept for replay), boot-ROM garbage and heartbeats. Used by the tests and by
tools/fake_radio.py for hand runs. No real radio, no sound, no window.
"""
from __future__ import annotations

import collections
import json
import random
import secrets
import socket
import threading
import time

from .engine import LED, LED_COUNT

MAX_LINE = 512


class FakeBuzzer:
    def __init__(self, mac: str, bid: int = 0, bat_pct: int = 90):
        self.mac = mac.upper()
        self.bid = bid
        self.bat_pct = bat_pct
        self.connected = True
        self.color = "#FFFFFF"
        self.round = 0              # round the buzzer thinks is armed (0 = none)
        self.press_no = {}          # round -> last press number
        self.leds = {}              # light index -> last `led` setting (cleared by fx "auto" and by an arm)
        self.btns = ["dome", "A", "B", "C", "D"]


class FakeRadio:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, hb_s: float = 1.0, status_s: float = 10.0,
                 send_garbage: bool = True, seed: int | None = None, more_limit: int = 0):
        self.lock = threading.RLock()
        self.rand = random.Random(seed)
        self.hb_s = hb_s
        self.status_s = status_s
        self.send_garbage = send_garbage
        self.mac = "24:6F:28:AA:00:01"
        self.ch = 1
        self.buzzers: dict[str, FakeBuzzer] = {}
        self.received: list[dict] = []          # every command the Pi sent (for test checks)
        self.events = collections.deque(maxlen=256)
        self.pair_open = False
        self.silent = False                      # True = stop heartbeats (simulates a hung radio)
        self.more_limit = more_limit             # >0: delivery lists longer than this are cut (acked_more/missing_more)
        self.busy_next = 0                       # >0: refuse that many commands with err "busy" (queue full)
        self.range = None                        # running range test {"bid", "end", "next"}
        self.range_every_s = 1.0                 # report interval (tests make it shorter)
        self.range_rssi = -58                    # last pong's RSSI in the reports; min = -6, avg = -2 from it
        self.range_loss = 5                      # loss_pct while the buzzer answers
        self.range_min_avg = True                # False = behave like older firmware (no rssi_min / rssi_avg)
        self._new_boot()
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind((host, port))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        self.client = None
        self.stop_flag = threading.Event()
        self.started = time.monotonic()
        self.threads = [threading.Thread(target=self._accept_loop, daemon=True, name="fake-radio-accept"),
                        threading.Thread(target=self._timer_loop, daemon=True, name="fake-radio-timer")]

    # ------------------------------------------------------------------ control (used by tests)
    def start(self):
        for t in self.threads:
            t.start()
        return self

    def stop(self):
        self.stop_flag.set()
        try:
            self.srv.close()
        except OSError:
            pass
        self.unplug()

    def add_buzzer(self, mac: str, bid: int = 0, bat_pct: int = 90) -> FakeBuzzer:
        with self.lock:
            b = FakeBuzzer(mac, bid, bat_pct)
            self.buzzers[b.mac] = b
            return b

    def buzzer(self, who) -> FakeBuzzer:
        with self.lock:
            if isinstance(who, str):
                return self.buzzers[who.upper()]
            for b in self.buzzers.values():
                if b.bid == who:
                    return b
            raise KeyError(f"no fake buzzer with bid {who}")

    def request_pair(self, who) -> None:
        """Buzzer without an ID presses its dome (or holds it in pairing mode): PAIR_REQ."""
        b = self.buzzer(who)
        self._emit({"ev": "pair_req", "mac": b.mac, "bid": b.bid, "fw": "fake-0.1", "btns": b.btns,
                    "leds": LED_COUNT})

    def press(self, who, btn: str = "dome", after_ms: float | None = None, t_us: int | None = -1,
              before_lock: bool = False) -> dict | None:
        """A button press. Time = real time since the round's time zero, or after_ms after it,
        or an exact t_us. t_us=None forces 'no time' (as after a radio restart). before_lock=True: a press made
        before the lock that only arrives now (slow radio retries), so it still carries its round and time."""
        with self.lock:
            b = self.buzzer(who)
            if not b.connected:
                return None
            if before_lock and b.round == 0 and self.locked:
                b.round = max(self.locked)
            rnd = b.round if b.round and (before_lock or b.round not in self.locked) else 0
            if rnd == 0 or t_us is None:
                t = None
            elif t_us != -1:
                t = t_us
            elif rnd not in self.arm_times:      # radio restarted after arming: copy times are lost
                t = None
            elif after_ms is not None:
                t = int(after_ms * 1000)
            else:
                t = int((time.monotonic() - self.arm_times[rnd]) * 1e6)
            b.press_no[rnd] = b.press_no.get(rnd, 0) + 1
            ev = {"ev": "press", "bid": b.bid, "mac": b.mac, "round": rnd, "btn": btn, "t_us": t,
                  "press_no": b.press_no[rnd], "rssi": -55}
            self._emit(ev)
            return ev

    def repeat_last_press(self) -> None:
        """After a radio restart a press whose confirmation was lost can come again (A5)."""
        with self.lock:
            last = next((e for e in reversed(self.events) if e["ev"] == "press"), None)
            if last:
                ev = dict(last)
                ev.pop("n", None)
                self._emit(ev)

    def drop(self, who) -> None:
        with self.lock:
            b = self.buzzer(who)
            b.connected = False
            self._emit({"ev": "buzzer_lost", "bid": b.bid, "mac": b.mac, "last_seen_ms": 6000})

    def restore(self, who) -> None:
        with self.lock:
            b = self.buzzer(who)
            b.connected = True
            self._emit({"ev": "buzzer_back", "bid": b.bid, "mac": b.mac})

    def status_all(self) -> None:
        with self.lock:
            for b in self.buzzers.values():
                if b.connected and b.bid:
                    self._emit({"ev": "status", "bid": b.bid, "mac": b.mac, "bat_pct": b.bat_pct,
                                "bat_mv": 3300 + b.bat_pct * 9, "rssi": -60, "rssi_b": -62, "fw": "fake-0.1",
                                "up_s": int(time.monotonic() - self.started)})

    def restart(self) -> None:
        """Radio reboots: new boot id, event numbers from 1, arm times lost (buzzers keep their round).
        The radio counts round-0 press numbers itself, so those start again at 1 (PROTOCOL.md A5)."""
        with self.lock:
            self._new_boot()
            for b in self.buzzers.values():
                b.press_no.pop(0, None)
            c = self.client
        if c:
            self._write_raw(b"ets Jun  8 2016 00:22:57\r\nrst:0x1 (POWERON_RESET),boot:0x13\r\n")
            self._send_hello()

    def unplug(self) -> None:
        """USB cable out: the connection drops, the radio keeps running and buffering events."""
        with self.lock:
            c, self.client = self.client, None
        if c:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            c.close()

    def commands(self, name: str) -> list[dict]:
        with self.lock:
            return [c for c in self.received if c.get("cmd") == name]

    def wait_for(self, pred, timeout: float = 3.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if pred(self):
                    return True
            time.sleep(0.01)
        return False

    @property
    def connected(self) -> bool:
        return self.client is not None

    # ------------------------------------------------------------------ internals
    def _new_boot(self):
        self.boot = secrets.token_hex(4)
        self.n = 0
        self.events.clear()
        self.arm_times: dict[int, float] = {}
        self.locked: set = set()
        self.synced = False
        self.range = None                        # a restart ends a range test

    def _emit(self, ev: dict) -> None:
        with self.lock:
            self.n += 1
            ev = dict(ev)
            ev["n"] = self.n
            self.events.append(ev)
            if self.synced:
                self._send(ev)

    def _send(self, obj: dict) -> None:
        line = json.dumps(obj, separators=(",", ":")) + "\n"
        self._write_raw(line.encode("utf-8"))

    def _write_raw(self, data: bytes) -> None:
        with self.lock:
            c = self.client
            if c is None:
                return
            try:
                c.sendall(data)
            except OSError:
                self.client = None

    def _send_hello(self):
        self._send({"ev": "hello", "role": "hub_radio", "proto": 1, "fw": "fake-0.1", "mac": self.mac,
                    "ch": self.ch, "boot": self.boot, "n": self.n, "max_line": MAX_LINE})

    def _accept_loop(self):
        while not self.stop_flag.is_set():
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.unplug()
            with self.lock:
                self.client = c
                self.synced = False
            if self.send_garbage:
                self._write_raw(b"\x00\xffets Jun  8 2016 00:22:57\r\nnot json {\n")
            self._send_hello()
            threading.Thread(target=self._read_loop, args=(c,), daemon=True, name="fake-radio-read").start()

    def _timer_loop(self):
        last_hb = last_status = time.monotonic()
        while not self.stop_flag.wait(0.05):
            now = time.monotonic()
            if self.client is not None and not self.silent and now - last_hb >= self.hb_s:
                last_hb = now
                with self.lock:
                    seen = sum(1 for b in self.buzzers.values() if b.connected and b.bid)
                    self._send({"ev": "hb", "n": self.n, "up_s": int(now - self.started), "ch": self.ch,
                                "buzzers": seen, "txq": 0})
            if self.status_s and now - last_status >= self.status_s:
                last_status = now
                self.status_all()
            with self.lock:
                if self.range and now >= self.range["next"]:
                    self._range_report(now)

    def _range_report(self, now: float) -> None:
        """One `range` event, like the radio's once-a-second report (rssi = last pong, min/avg of this second)."""
        r = self.range
        b = next((x for x in self.buzzers.values() if x.bid == r["bid"]), None)
        ev = {"ev": "range", "bid": r["bid"], "rssi": self.range_rssi, "rssi_b": self.range_rssi - 2}
        if b is None or not b.connected:
            ev.update(loss_pct=100, rssi_min=None, rssi_avg=None)
        else:
            ev.update(loss_pct=self.range_loss, rssi_min=self.range_rssi - 6, rssi_avg=self.range_rssi - 2)
        if not self.range_min_avg:                      # older radio firmware: no rssi_min / rssi_avg
            ev.pop("rssi_min")
            ev.pop("rssi_avg")
        self._emit(ev)
        r["next"] = now + self.range_every_s
        if now >= r["end"]:
            self.range = None

    def _read_loop(self, c):
        buf = b""
        while not self.stop_flag.is_set():
            try:
                data = c.recv(4096)
            except OSError:
                break
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self._handle_line(line)
        with self.lock:
            if self.client is c:
                self.client = None
        try:
            c.close()
        except OSError:
            pass

    def _reply_ok(self, cid, **extra):
        self._send({"ev": "ok", "id": cid, **extra})

    def _targets(self, to):
        with self.lock:
            live = [b for b in self.buzzers.values() if b.bid and b.connected]
            if to in (None, "all"):
                return live, []
            want = set(to)
            hit = [b for b in live if b.bid in want]
            missing = sorted(want - {b.bid for b in hit})
            return hit, missing

    @staticmethod
    def _light_index(i):
        """A light given by name ("dome", "band", "A".."D") or chain index (PROTOCOL.md A4.2); None if invalid."""
        if isinstance(i, str):
            return LED.get(i)
        if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < LED_COUNT:
            return i
        return None

    def _bad_lights(self, leds):
        for l in leds or []:
            if not isinstance(l, dict) or self._light_index(l.get("i")) is None:
                return "leds"
        return None

    def _set_lights(self, b, leds):
        for l in leds or []:
            i = self._light_index(l.get("i"))
            if l.get("fx") == "auto":
                b.leds.pop(i, None)
            else:
                b.leds[i] = dict(l, i=i)

    def shown(self, who, light) -> dict | None:
        """What a light shows now (None = its normal look). The band copies the dome unless set on its own."""
        with self.lock:
            b = self.buzzer(who)
            i = self._light_index(light)
            if i == LED["band"] and i not in b.leds:
                i = LED["dome"]
            return b.leds.get(i)

    def _delivery(self, cid, hit, missing):
        ev = {"ev": "delivery", "id": cid, "acked": sorted(b.bid for b in hit), "missing": list(missing)}
        for key in ("acked", "missing"):        # the real radio cuts lists that would make the line too long
            if self.more_limit and len(ev[key]) > self.more_limit:
                ev[key + "_more"] = len(ev[key]) - self.more_limit
                ev[key] = ev[key][:self.more_limit]
        self._emit(ev)

    def _handle_line(self, line: bytes):
        if len(line) + 1 > MAX_LINE:
            self._send({"ev": "err", "id": 0, "code": "line_too_long", "msg": "line too long"})
            return
        try:
            cmd = json.loads(line.decode("utf-8"))
        except ValueError:
            self._send({"ev": "err", "id": 0, "code": "bad_json", "msg": "bad json"})
            return
        if not isinstance(cmd, dict):
            return
        with self.lock:
            self.received.append(cmd)
            cid = cmd.get("id", 0)
            name = cmd.get("cmd")
            if self.busy_next > 0 and name not in ("info", "sync", "config"):
                self.busy_next -= 1
                self._send({"ev": "err", "id": cid, "code": "busy", "msg": "queue full"})
                return
            if name == "info":
                self._send_hello()
            elif name == "sync":
                after = cmd.get("after", 0) if cmd.get("boot") == self.boot else 0
                self._reply_ok(cid)
                for ev in list(self.events):
                    if ev["n"] > after:
                        self._send(ev)
                self.synced = True
            elif name == "list":
                for b in self.buzzers.values():
                    if b.bid:
                        self._emit({"ev": "buzzer", "bid": b.bid, "mac": b.mac, "fw": "fake-0.1",
                                    "bat_pct": b.bat_pct, "rssi": -60, "last_seen_ms": 0 if b.connected else 9000})
                self._reply_ok(cid)
            elif name == "config":
                self._reply_ok(cid)
            elif name == "arm":
                rnd = cmd.get("round")
                if not isinstance(rnd, int) or not 1 <= rnd <= 65535:
                    self._send({"ev": "err", "id": cid, "code": "bad_args", "msg": "round"})
                    return
                self._reply_ok(cid)
                self.arm_times[rnd] = time.monotonic()
                hit, missing = self._targets(cmd.get("to", "all"))
                bad = self._bad_lights(cmd.get("leds"))
                if bad:
                    self._send({"ev": "err", "id": cid, "code": "bad_args", "msg": bad})
                    return
                for b in hit:
                    b.round = rnd
                    b.leds = {}
                    self._set_lights(b, cmd.get("leds"))
                if cmd.get("to", "all") != "all":   # an arm with a list disarms everyone else (A4.1)
                    for b in self.buzzers.values():
                        if b.bid and b.connected and b not in hit:
                            b.round = 0
                            b.leds = {}
                self._delivery(cid, hit, missing)
            elif name == "lock":
                self._reply_ok(cid)
                self.locked.add(cmd.get("round"))
                hit, missing = self._targets(cmd.get("to", "all"))
                for b in hit:
                    if b.round == cmd.get("round"):
                        b.round = 0
                self._delivery(cid, hit, missing)
            elif name in ("led", "reveal", "identify", "sleep"):
                bad = self._bad_lights(cmd.get("leds")) if name == "led" else None
                if bad:
                    self._send({"ev": "err", "id": cid, "code": "bad_args", "msg": bad})
                    return
                self._reply_ok(cid)
                hit, missing = self._targets(cmd.get("to", "all"))
                if name == "led":
                    for b in hit:
                        self._set_lights(b, cmd.get("leds"))
                self._delivery(cid, hit, missing)
            elif name == "pair_mode":
                self.pair_open = bool(cmd.get("on"))
                self._reply_ok(cid)
            elif name == "assign":
                # like the real radio: never "unknown_bid"; a buzzer it can't reach shows up in delivery.missing
                # (the real one keeps retrying for 30 s)
                b = self.buzzers.get(str(cmd.get("mac", "")).upper())
                bid = int(cmd.get("bid") or 0)
                self._reply_ok(cid)
                if b is None or not b.connected:
                    self._delivery(cid, [], [bid])
                    return
                if bid != b.bid:                      # a new ID drops the round (and, on the real buzzer,
                    b.round = 0                       # its unconfirmed presses; the fake has none waiting)
                b.bid = bid
                b.color = cmd.get("color", b.color)
                self._emit({"ev": "assigned", "mac": b.mac, "bid": b.bid})
                self._delivery(cid, [b], [])
            elif name == "range_test":
                bid, secs = cmd.get("bid"), cmd.get("s", 30)
                if not isinstance(bid, int) or not 1 <= bid <= 65534 or not isinstance(secs, int) \
                        or not 0 <= secs <= 120:
                    self._send({"ev": "err", "id": cid, "code": "bad_args", "msg": "bid / s 0-120"})
                    return
                self._reply_ok(cid)
                now = time.monotonic()
                self.range = {"bid": bid, "end": now + secs, "next": now + self.range_every_s} if secs else None
            elif name in ("unassign", "set_channel", "fw_update"):
                self._reply_ok(cid)
            else:
                self._send({"ev": "err", "id": cid, "code": "unknown_cmd", "msg": str(name)})

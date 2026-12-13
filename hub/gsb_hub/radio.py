"""Link to the hub radio ESP32: one JSON object per line (code/firmware/PROTOCOL.md part A).

RadioLink runs in its own thread. It opens a transport, does the hello / sync handshake, drops repeated
events (same boot, event number already seen), and hands every event to `on_event` (the hub's queue).
Commands from the engine go out through send(); the link adds the command `id`.

Transports (the --radio option):
  auto                 Pi: try every USB serial port (last radio port first, then CP2102, then CH340, then others)
                       and accept the one whose hello says role hub_radio
  serial:/dev/ttyUSB0  a fixed serial port (Linux, termios; standard library only)
  tcp:127.0.0.1:7777   the fake radio (gsb_hub.fakeradio) for PC tests
  none                 no radio (show and host pages still work; "radio lost" is shown)
"""
from __future__ import annotations

import glob
import json
import os
import select
import socket
import threading
import time

MAX_LINE = 512
BAUD = 921600
HELLO_WAIT_S = 2.0
HB_TIMEOUT_S = 3.0
UNNUMBERED = frozenset(("hello", "hb", "ok", "err", "log"))
RETRY_S = 2.0
BUSY_RETRY_S = 0.25         # a command refused with "busy" (radio queue full) is sent once more after this
RECENT_KEEP = 200           # sent commands remembered for that resend


class TransportError(Exception):
    pass


class Transport:
    name = "?"

    def read_chunk(self, timeout: float) -> bytes:
        raise NotImplementedError

    def write(self, data: bytes) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass


class TcpTransport(Transport):
    def __init__(self, host: str, port: int):
        self.name = f"tcp:{host}:{port}"
        try:
            self.sock = socket.create_connection((host, port), timeout=2.0)
        except OSError as e:
            raise TransportError(f"cannot connect to {self.name}: {e}")
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def read_chunk(self, timeout):
        r, _, _ = select.select([self.sock], [], [], timeout)
        if not r:
            return b""
        try:
            data = self.sock.recv(4096)
        except OSError as e:
            raise TransportError(str(e))
        if not data:
            raise TransportError("radio closed the connection")
        return data

    def write(self, data):
        try:
            self.sock.sendall(data)
        except OSError as e:
            raise TransportError(str(e))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class SerialTransport(Transport):
    """Raw 8N1 serial with termios (Linux / Pi). Not available on Windows: use the fake radio there."""

    def __init__(self, path: str, baud: int = BAUD):
        self.name = f"serial:{path}"
        self.path = path
        try:
            import termios
        except ImportError:
            raise TransportError("serial ports need Linux (termios); on a PC use --radio tcp:... with the fake radio")
        speed = getattr(termios, f"B{baud}", None)
        if speed is None:
            raise TransportError(f"baud rate {baud} not supported here")
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError as e:
            raise TransportError(f"cannot open {path}: {e}")
        try:
            attrs = termios.tcgetattr(self.fd)
            attrs[0] = 0                                                    # iflag
            attrs[1] = 0                                                    # oflag
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL         # cflag: 8N1, no flow control
            attrs[3] = 0                                                    # lflag: raw
            attrs[4] = attrs[5] = speed
            attrs[6][termios.VMIN] = 0
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
            termios.tcflush(self.fd, termios.TCIOFLUSH)
        except Exception as e:  # noqa: BLE001 - any termios failure means this port is unusable
            os.close(self.fd)
            raise TransportError(f"cannot set up {path}: {e}")

    def read_chunk(self, timeout):
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return b""
        try:
            data = os.read(self.fd, 4096)
        except OSError as e:
            raise TransportError(str(e))
        if not data:
            raise TransportError("serial port closed (unplugged?)")
        return data

    def write(self, data):
        view = memoryview(data)
        deadline = time.monotonic() + 1.0
        while view:
            _, w, _ = select.select([], [self.fd], [], 0.2)
            if time.monotonic() > deadline:
                raise TransportError("serial write timed out")
            if not w:
                continue
            try:
                n = os.write(self.fd, view)
            except BlockingIOError:
                continue
            except OSError as e:
                raise TransportError(str(e))
            view = view[n:]

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


# USB serial chips seen on ESP32 boards (vendor:product). The chip alone never decides which port is the radio:
# buzzers (donated boards, CH340) and a WROOM-32U hub radio can have the same chip, so every port must answer
# with a hello of role "hub_radio" first (PROTOCOL.md A2). The chip only sets the order the ports are tried in.
CHIPS = {"10c4": "CP210x", "1a86": "CH34x"}           # by USB vendor; CH9102 is also 1a86
CHIP_ORDER = {"CP210x": 0, "CH34x": 1}                # anything else (FTDI, native USB/ACM) comes last


def _usb_vendor(name: str, root: str) -> str | None:
    """USB vendor id (lower-case hex) of a tty like 'ttyUSB0', read from sysfs; None if unknown."""
    dev = os.path.join(root, "sys", "class", "tty", name, "device")
    if not os.path.exists(dev):
        return None
    d = os.path.realpath(dev)
    for _ in range(5):                       # ttyUSB: port -> interface -> USB device; ttyACM: interface -> device
        try:
            with open(os.path.join(d, "idVendor"), "r", encoding="ascii") as f:
                return f.read().strip().lower()
        except OSError:
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def list_ports(root: str = "/") -> list[tuple[str, str]]:
    """Every USB serial port as (path, chip name), chip 'other' if unknown."""
    dev_dir = os.path.join(root, "dev")
    by_id = {}
    for link in glob.glob(os.path.join(dev_dir, "serial", "by-id", "*")):
        base = os.path.basename(link).lower()
        chip = "CP210x" if "silicon_labs" in base or "cp210" in base else "CH34x" if "1a86" in base else None
        if chip:
            by_id[os.path.realpath(link)] = chip
    out = []
    for p in sorted(glob.glob(os.path.join(dev_dir, "ttyUSB*")) + glob.glob(os.path.join(dev_dir, "ttyACM*"))):
        chip = CHIPS.get(_usb_vendor(os.path.basename(p), root) or "") or by_id.get(os.path.realpath(p)) or "other"
        out.append((p, chip))
    return out


def candidate_ports(root: str = "/", prefer: str | None = None) -> list[str]:
    """Ports to try for the hub radio, in order: the last port that answered as the radio, then CP210x, then
    CH34x, then any other USB serial port. Each one is accepted only after a hello with role hub_radio."""
    ports = list_ports(root)
    ports.sort(key=lambda pc: (pc[0] != prefer, CHIP_ORDER.get(pc[1], 2), pc[0]))
    return [p for p, _ in ports]


def open_transport(spec: str, prefer: str | None = None) -> list:
    """Return a list of factories to try in order (auto may give several ports; `prefer` = the port that was
    the radio last time, tried first)."""
    if spec.startswith("tcp:"):
        host, _, port = spec[4:].rpartition(":")
        return [lambda: TcpTransport(host or "127.0.0.1", int(port))]
    if spec.startswith("serial:"):
        path = spec[7:]
        return [lambda: SerialTransport(path)]
    if spec == "auto":
        return [(lambda p=p: SerialTransport(p)) for p in candidate_ports(prefer=prefer)]
    raise ValueError(f"unknown radio spec '{spec}'")


def encode(cmd: dict) -> bytes:
    line = json.dumps(cmd, separators=(",", ":"), ensure_ascii=False) + "\n"
    data = line.encode("utf-8")
    if len(data) > MAX_LINE:
        raise ValueError(f"command too long for the radio ({len(data)} > {MAX_LINE} bytes): {cmd.get('cmd')}")
    return data


def decode(line: bytes):
    """One line -> event dict, or None for anything to skip (boot text, bad JSON, no 'ev')."""
    try:
        obj = json.loads(line.decode("utf-8", errors="replace"))
    except ValueError:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("ev"), str):
        return None
    return obj


class RadioLink:
    def __init__(self, spec: str, on_event, log=None):
        if spec != "none":
            open_transport(spec) if not spec == "auto" else None   # raises ValueError for a bad spec
        self.spec = spec
        self.on_event = on_event
        self.log = log or (lambda msg: None)
        self.boot = ""            # last boot id seen
        self.last_n = 0           # last numbered event handled
        self.next_id = 1
        self.t = None
        self.tr = None
        self.lock = threading.Lock()
        self.stop_flag = threading.Event()
        self.connected = False
        self.port: str | None = None          # serial port that last answered as the hub radio (tried first)
        self.errors: list[dict] = []
        self.recent: dict[int, dict] = {}     # id -> command, the last RECENT_KEEP sent (for a "busy" resend)
        self.retry: list[tuple] = []          # (when, command) waiting to be sent once more
        self.retried: set[int] = set()        # ids that are a resend (never resent again)

    # --- public ---------------------------------------------------------------
    def start(self):
        if self.spec == "none":
            self.on_event({"ev": "link_down", "error": "no radio configured"})
            return
        self.t = threading.Thread(target=self._run, name="radio-link", daemon=True)
        self.t.start()

    def stop(self):
        self.stop_flag.set()
        with self.lock:
            if self.tr:
                self.tr.close()
        if self.t:
            self.t.join(timeout=3)

    def send(self, cmd: dict) -> int | None:
        """Send one command; returns its id, or None if the radio isn't connected (the engine re-sends
        what matters after the next hello)."""
        with self.lock:
            if not self.connected or self.tr is None:
                return None
            cmd = dict(cmd)
            cmd["id"] = self.next_id
            self.next_id = self.next_id + 1 if self.next_id < 2 ** 31 - 1 else 1
            try:
                self.tr.write(encode(cmd))
            except ValueError as e:
                self.log(str(e))
                return None
            except TransportError as e:
                self.log(f"radio write failed: {e}")
                self.tr.close()
                self.connected = False
                return None
            self.recent[cmd["id"]] = cmd
            if len(self.recent) > RECENT_KEEP:
                del self.recent[next(iter(self.recent))]
            return cmd["id"]

    def _resend_due(self):
        """Send commands the radio refused as "busy" (its queue was full), once, BUSY_RETRY_S later."""
        if not self.retry:
            return
        now = time.monotonic()
        due = [c for t, c in self.retry if t <= now]
        self.retry = [(t, c) for t, c in self.retry if t > now]
        for cmd in due:
            new_id = self.send({k: v for k, v in cmd.items() if k != "id"})
            if new_id is not None:
                self.retried.add(new_id)
                if len(self.retried) > RECENT_KEEP:
                    self.retried.discard(min(self.retried))

    # --- thread ---------------------------------------------------------------
    def _run(self):
        while not self.stop_flag.is_set():
            factories = open_transport(self.spec, prefer=self.port)
            if not factories:
                self.on_event({"ev": "link_down", "error": "no radio port found"})
            for make in factories:
                if self.stop_flag.is_set():
                    break
                try:
                    tr = make()
                except TransportError as e:
                    self.on_event({"ev": "link_down", "error": str(e)})
                    continue
                self._session(tr)
                if self.stop_flag.is_set():
                    break
            self.stop_flag.wait(RETRY_S)

    def _session(self, tr: Transport):
        buf = b""
        got_hello = False
        sent_info = False
        opened = time.monotonic()
        last_rx = opened
        with self.lock:
            self.tr = tr
        try:
            while not self.stop_flag.is_set():
                now = time.monotonic()
                if not got_hello and not sent_info and now - opened > HELLO_WAIT_S:
                    tr.write(encode({"cmd": "info", "id": 0}))
                    sent_info = True
                if not got_hello and now - opened > HELLO_WAIT_S * 2:
                    raise TransportError(f"no hello from {tr.name} (not the hub radio?)")
                if got_hello and now - last_rx > HB_TIMEOUT_S:
                    raise TransportError("radio lost (no heartbeat)")
                if got_hello:
                    self._resend_due()
                chunk = tr.read_chunk(0.1)
                if not chunk:
                    continue
                last_rx = now
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if len(line) + 1 > MAX_LINE:
                        continue
                    ev = decode(line.rstrip(b"\r"))
                    if ev is None:
                        continue
                    if ev["ev"] == "hello":
                        if ev.get("role") != "hub_radio":
                            raise TransportError(f"{tr.name} is not the hub radio")
                        got_hello = True
                        self._hello(tr, ev)
                    elif got_hello:
                        self._event(ev)
                if len(buf) > 4 * MAX_LINE:     # garbage without newlines
                    buf = b""
        except TransportError as e:
            self.on_event({"ev": "link_down", "error": str(e)})
        finally:
            with self.lock:
                self.connected = False
                self.tr = None
            tr.close()

    def _hello(self, tr, ev):
        boot = str(ev.get("boot", ""))
        new_boot = boot != self.boot
        after = self.last_n if not new_boot else 0
        with self.lock:
            self.connected = True
        self.port = getattr(tr, "path", None)
        # A2 step 3: replay what we missed (same boot) or everything since the restart (new boot)
        self.send({"cmd": "sync", "after": after, "boot": self.boot})
        if new_boot:
            self.boot = boot
            self.last_n = 0
            self.send({"cmd": "config"})
        ev = dict(ev)
        ev["new_boot"] = new_boot
        ev["port"] = self.port                # which serial port is the radio (the Pi flasher uses it, C1)
        self.on_event(ev)

    def _event(self, ev):
        n = ev.get("n")
        # hello/hb/ok/err/log are not numbered: their "n" is the radio's LAST event number (PROTOCOL.md A3), so
        # they must never be dropped as replays (that silenced every heartbeat after the first press)
        if isinstance(n, int) and ev["ev"] not in UNNUMBERED:
            if n <= self.last_n:
                return                       # replayed event we already handled
            self.last_n = n
        if ev["ev"] == "err":
            self.errors.append(ev)
            del self.errors[:-20]
            cid = ev.get("id")
            self.log(f"radio refused command {cid}: {ev.get('code')} {ev.get('msg', '')}")
            with self.lock:
                cmd = self.recent.pop(cid, None) if isinstance(cid, int) else None
            if ev.get("code") == "busy" and cmd is not None and cid not in self.retried:
                self.retry.append((time.monotonic() + BUSY_RETRY_S, cmd))
                self.log(f"radio busy: sending command {cid} ({cmd.get('cmd')}) once more")
        self.on_event(ev)

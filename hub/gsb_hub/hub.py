"""The hub: one thread runs the game. Everything else (web requests, the radio link) puts work on its queue.

Data folder layout (on the Pi: the writable SSD part):
  quizzes/<id>/quiz.json + media/      quizzes
  config/host.json                     host password (device only)
  config/buzzers.json                  pairing table MAC -> buzzer id
  saves/current.json                   running game (players, scores, next question) for resume after power loss
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time

from . import quiz as quiz_mod
from .commands import COMMANDS, CommandError, check_args
from .engine import Game
from .radio import RadioLink

TICK_S = 0.05


class Hub:
    def __init__(self, data_dir: str, radio_spec: str = "none", web_dir: str | None = None, dev: bool = False,
                 clock=time.monotonic, log=None, host_url: str = ""):
        self.data_dir = os.path.abspath(data_dir)
        self.quiz_dir = os.path.join(self.data_dir, "quizzes")
        self.config_dir = os.path.join(self.data_dir, "config")
        self.save_path = os.path.join(self.data_dir, "saves", "current.json")
        self.pairs_path = os.path.join(self.config_dir, "buzzers.json")
        for d in (self.quiz_dir, self.config_dir, os.path.dirname(self.save_path)):
            os.makedirs(d, exist_ok=True)
        self.web_dir = web_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        self.log = log or (lambda msg: None)
        self.game = Game(clock=clock, dev=dev)
        self.game.host_url = host_url
        self.game.set_pairs(self._read_json(self.pairs_path, {}).get("pairs", {}))
        self.q: queue.Queue = queue.Queue()
        self.subs: list[tuple[str, queue.Queue]] = []
        self.subs_lock = threading.Lock()
        self.last_version = -1
        self.stop_flag = threading.Event()
        self.thread = None
        self.radio = RadioLink(radio_spec, lambda ev: self.q.put(("radio", ev, None)), log=self.log)

    # --- life cycle -------------------------------------------------------------
    def start(self):
        self.thread = threading.Thread(target=self._loop, name="game-loop", daemon=True)
        self.thread.start()
        self.radio.start()

    def stop(self):
        self.radio.stop()
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=3)
        with self.subs_lock:
            for _, sq in self.subs:
                sq.put(None)

    def call(self, fn, timeout: float = 5.0):
        """Run fn(game) on the game thread and return its result (re-raising its error)."""
        box = {}
        done = threading.Event()
        self.q.put(("call", fn, (box, done)))
        if not done.wait(timeout):
            raise TimeoutError("game loop did not answer")
        if "error" in box:
            raise box["error"]
        return box["result"]

    # --- API used by the web server ------------------------------------------------
    def command(self, cmd: str, args: dict | None = None, source: str = "host") -> dict:
        args = dict(args or {})
        spec = COMMANDS.get(cmd)
        if spec is None:
            raise CommandError(f"unknown command '{cmd}'")
        if spec.get("hub"):
            check_args(cmd, args)
            return self.call(lambda g: getattr(self, "hub_" + cmd)(g, **args))
        return self.call(lambda g: g.handle(cmd, args, source))

    def snapshot(self, role: str) -> dict:
        return self.call(lambda g: g.snapshot(role))

    def subscribe(self, role: str) -> queue.Queue:
        sq: queue.Queue = queue.Queue(maxsize=50)
        with self.subs_lock:
            self.subs.append((role, sq))
        try:
            sq.put_nowait(self.snapshot(role))
        except queue.Full:
            pass
        return sq

    def unsubscribe(self, sq) -> None:
        with self.subs_lock:
            self.subs = [(r, q) for r, q in self.subs if q is not sq]

    def list_quizzes(self) -> list[dict]:
        return quiz_mod.list_quizzes(self.quiz_dir)

    def has_save(self) -> bool:
        return os.path.isfile(self.save_path)

    # --- hub-level commands (they touch files) -----------------------------------
    def _load_quiz_file(self, quiz_id: str) -> dict:
        if not quiz_mod.valid_id(quiz_id):
            raise CommandError("That quiz can't be found.")
        try:
            return quiz_mod.load(os.path.join(self.quiz_dir, quiz_id))
        except quiz_mod.QuizError as e:
            raise CommandError(str(e))

    def _apply_theme(self, g: Game) -> None:
        theme = g.settings.get("theme", "primetime")
        data = self.theme_info(theme)
        leds = data.get("led_colors", {})
        if isinstance(leds.get("answers"), dict):
            g.answer_colors.update({k: v for k, v in leds["answers"].items() if k in "ABCD"})
        for k in ("right", "wrong"):
            if isinstance(leds.get(k), str):
                g.reveal_colors[k] = leds[k]

    def theme_info(self, name: str) -> dict:
        if not quiz_mod.valid_id(name):
            name = "primetime"
        for n in (name, "primetime"):
            d = self._read_json(os.path.join(self.web_dir, "themes", n, "theme.json"), None)
            if d is not None:
                return d
        return {}

    def hub_load_quiz(self, g: Game, quiz_id: str) -> dict:
        qz = self._load_quiz_file(quiz_id)
        warnings = g.load_quiz(qz)
        self._apply_theme(g)
        return {"ok": True, "warnings": warnings}

    def hub_resume_game(self, g: Game) -> dict:
        data = self._read_json(self.save_path, None)
        if not data or not data.get("quiz_id"):
            raise CommandError("no saved game")
        qz = self._load_quiz_file(data["quiz_id"])
        g.load_quiz(qz)
        self._apply_theme(g)
        g.restore(data)
        return {"ok": True}

    # --- the loop ----------------------------------------------------------------
    def _loop(self):
        g = self.game
        while not self.stop_flag.is_set():
            try:
                kind, a, b = self.q.get(timeout=TICK_S)
            except queue.Empty:
                kind = None
            if kind == "radio":
                try:
                    g.radio_event(a)
                except Exception as e:  # noqa: BLE001 - a bad radio line must never stop the show
                    self.log(f"radio event failed: {e!r} {a!r}")
            elif kind == "call":
                box, done = b
                try:
                    box["result"] = a(g)
                except Exception as e:  # noqa: BLE001 - handed back to the caller
                    box["error"] = e
                done.set()
            try:
                g.tick()
            except Exception as e:  # noqa: BLE001
                self.log(f"tick failed: {e!r}")
            for cmd in g.take_outbox():
                self.radio.send(cmd)
            self._persist(g)
            if g.version != self.last_version:
                self.last_version = g.version
                self._broadcast(g)

    def _broadcast(self, g: Game):
        with self.subs_lock:
            subs = list(self.subs)
        cache = {}
        for role, sq in subs:
            if role not in cache:
                cache[role] = g.snapshot(role)
            try:
                sq.put_nowait(cache[role])
            except queue.Full:          # a stuck page: drop its oldest update, it re-renders from the next
                try:
                    sq.get_nowait()
                    sq.put_nowait(cache[role])
                except (queue.Empty, queue.Full):
                    pass

    def _persist(self, g: Game):
        if g.save_needed:
            g.save_needed = False
            if g.quiz is not None:
                try:
                    quiz_mod.atomic_write_json(self.save_path, g.save_data())
                except OSError as e:
                    self.log(f"autosave failed: {e}")
        if g.pairs_dirty:
            g.pairs_dirty = False
            try:
                quiz_mod.atomic_write_json(self.pairs_path, {"pairs": g.pairs})
            except OSError as e:
                self.log(f"saving the pairing table failed: {e}")

    @staticmethod
    def _read_json(path, default):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

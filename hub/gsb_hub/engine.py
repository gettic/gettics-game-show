"""Game engine: the one place where game state changes.

Pure logic: no files, no network, no threads. Time comes from an injected clock (seconds, monotonic),
so tests drive it with a fake clock. Inputs: commands (handle), radio events (radio_event), time (tick).
Outputs: snapshot(role) for the pages, `outbox` with commands for the hub radio, `save_needed` flag.

Phases: lobby -> question -> reveal -> (scores) -> question ... -> finished
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import settings as settings_mod
from .commands import COMMANDS, CommandError, check_args
from .modes import make_mode

# Player colors by join order (the theme can restyle them; the buzzer LED gets the hex).
PALETTE = (
    ("red", "#e0454c"), ("orange", "#e8912a"), ("yellow", "#e6c843"), ("green", "#7cc444"),
    ("teal", "#2fc7b0"), ("blue", "#3f9de0"), ("purple", "#9473e6"), ("pink", "#e05fb4"),
    ("white", "#e8e8ea"), ("tan", "#c99563"),
)
EXTRA_COLOR = ("grey", "#9aa3b5")

# Buzzer lights (PROTOCOL.md A4.2, the single source): the ONE place in the hub that knows the LED layout.
# Commands use the NAMES (the radio turns them into chain indexes); the numbers are only for the fake radio.
# "dome" = main thumb button (player color, buzz winner); "band" = glow band, copies the dome by itself, so the
# hub never sets it; "A".."D" = answer buttons. Light index is not button number: button A is light 2.
LED = {"dome": 0, "band": 1, "A": 2, "B": 3, "C": 4, "D": 5}
LED_COUNT = 6                   # lights on one buzzer (pair_req.leds)


@dataclass
class Player:
    id: int                     # = buzzer id from the radio
    name: str
    color: str
    color_name: str
    slot: int
    named: bool = False         # host has typed a name
    score: int = 0

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "color": self.color, "color_name": self.color_name,
                "slot": self.slot, "named": self.named, "score": self.score}


@dataclass
class Buzzer:
    id: int
    mac: str = ""
    connected: bool = True
    battery: int | None = None   # percent
    mv: int | None = None
    rssi: int | None = None
    fw: str | None = None
    last_seen: float = 0.0

    def public(self, now: float) -> dict:
        return {"id": self.id, "mac": self.mac, "connected": self.connected, "battery": self.battery, "mv": self.mv,
                "rssi": self.rssi, "fw": self.fw, "seen_s_ago": round(max(0.0, now - self.last_seen), 1)}


class Game:
    LED = LED                   # the modes read the light layout from here (no import loop with modes/)
    LED_COUNT = LED_COUNT

    def __init__(self, clock=time.monotonic, buzzer_timeout_s: float = 15.0, radio_timeout_s: float = 3.0,
                 dev: bool = False):
        self.clock = clock
        self.buzzer_timeout_s = buzzer_timeout_s
        self.radio_timeout_s = radio_timeout_s
        self.dev = dev
        self.quiz: dict | None = None
        self.settings: dict = settings_mod.defaults()
        self.phase = "lobby"
        self.players: dict[int, Player] = {}
        self.buzzers: dict[int, Buzzer] = {}
        self.join_waiting: list[int] = []      # buzzers that pressed but are not players (after the lobby)
        self.pos: tuple[int, int] | None = None   # (round index, question index) of the current question
        self.mode = None
        self.round_counter = 0
        self.paused = False
        self.pause_started = 0.0
        self.radio = {"connected": False, "fw": None, "proto": None, "last_line": 0.0, "error": None}
        self.sound = {"muted": False}
        self.score_log: list[dict] = []
        self.played: list[str] = []            # question ids finished this game
        self.outbox: list[dict] = []
        self.version = 0
        self.save_needed = False
        # pairing table (PROTOCOL.md A6): the Pi decides each buzzer's bid; saved by the hub in config/buzzers.json
        self.pairs: dict[str, int] = {}        # MAC -> bid
        self.pairs_dirty = False
        self.pair_open = False                 # host opened pairing
        self.auto_pair_in_lobby = True         # pairing is also open while in the lobby
        self.unknown_macs: list[str] = []      # presses from buzzers that are not paired (another set?)
        self.seen_presses: set = set()         # (mac, round, press_no) already handled
        self.last_delivery: dict | None = None
        # colors sent to the buzzers' LEDs; the hub fills these from the theme's theme.json
        self.answer_colors = {"A": "#FF8000", "B": "#00C8FF", "C": "#FF40A0", "D": "#20E040"}
        self.reveal_colors = {"right": "#00FF00", "wrong": "#FF0000"}
        self.host_url = ""                     # shown in the lobby (set on the device, e.g. http://gameshow.local/host)

    # ------------------------------------------------------------------ helpers
    def now(self) -> float:
        return self.clock()

    def changed(self, save: bool = False) -> None:
        self.version += 1
        if save:
            self.save_needed = True

    def send(self, cmd: dict) -> None:
        self.outbox.append(cmd)

    def take_outbox(self) -> list[dict]:
        out, self.outbox = self.outbox, []
        return out

    def reset_lights(self) -> None:
        """Back to the normal look on every buzzer (dome: player color, answer buttons dark). Lights set by `led`
        or `reveal` otherwise stay until the next `arm` (PROTOCOL.md A4.1), e.g. through the scoreboard."""
        self.send({"cmd": "led", "to": "all", "leds": [{"i": name, "fx": "auto"} for name in LED]})

    def new_round_id(self) -> int:
        self.round_counter = (self.round_counter % 65535) + 1
        return self.round_counter

    def question(self) -> dict | None:
        if self.quiz is None or self.pos is None:
            return None
        ri, qi = self.pos
        return self.quiz["rounds"][ri]["questions"][qi]

    def all_positions(self) -> list[tuple[int, int]]:
        if not self.quiz:
            return []
        return [(ri, qi) for ri, r in enumerate(self.quiz["rounds"]) for qi in range(len(r["questions"]))]

    def next_pos(self) -> tuple[int, int] | None:
        allp = self.all_positions()
        if not allp:
            return None
        if self.pos is None:
            return allp[0]
        i = allp.index(self.pos)
        return allp[i + 1] if i + 1 < len(allp) else None

    def add_points(self, pid: int, delta: int, reason: str) -> None:
        p = self.players.get(pid)
        if p is None or delta == 0:
            return
        p.score += delta
        q = self.question()
        self.score_log.append({"player": pid, "delta": delta, "reason": reason, "question": q["id"] if q else None})
        self.save_needed = True

    def player_ids(self) -> list[int]:
        return sorted(self.players)

    def connected_player_ids(self) -> list[int]:
        return [pid for pid in self.player_ids() if self.buzzers.get(pid) is None or self.buzzers[pid].connected]

    def add_player(self, bid: int) -> Player:
        if bid in self.players:
            return self.players[bid]
        used = {p.color for p in self.players.values()}
        color_name, color = next(((n, c) for n, c in PALETTE if c not in used), EXTRA_COLOR)
        slot = len(self.players) + 1
        if self.settings["join_mode"] == "fixed_numbers":
            name = f"Player {bid}"
        else:
            name = f"Player {slot}"
        p = Player(id=bid, name=name, color=color, color_name=color_name, slot=slot)
        self.players[bid] = p
        if bid in self.join_waiting:
            self.join_waiting.remove(bid)
        self.send_color(bid)
        self.changed(save=True)
        return p

    def mac_of(self, bid: int) -> str | None:
        for mac, b in self.pairs.items():
            if b == bid:
                return mac
        return None

    def send_color(self, bid: int) -> None:
        """Player color on the dome when idle: PROTOCOL.md `assign` carries it (same bid again)."""
        mac = self.mac_of(bid)
        p = self.players.get(bid)
        if mac and p:
            self.send({"cmd": "assign", "mac": mac, "bid": bid, "color": p.color})

    def pairing_open(self) -> bool:
        return self.pair_open or (self.auto_pair_in_lobby and self.phase == "lobby")

    def set_pairs(self, pairs: dict) -> None:
        self.pairs = {str(m).upper(): int(b) for m, b in (pairs or {}).items() if 1 <= int(b) <= 65534}

    def _pair_request(self, ev: dict) -> None:
        mac = str(ev.get("mac", "")).upper()
        if not mac:
            return
        if mac in self.pairs:
            bid = self.pairs[mac]          # known buzzer asking again (e.g. lost its flash): same id back
        elif not self.pairing_open():
            if mac not in self.unknown_macs:
                self.unknown_macs.append(mac)
            return
        else:
            used = set(self.pairs.values())
            want = ev.get("bid") or 0
            bid = want if (isinstance(want, int) and 1 <= want <= 65534 and want not in used) else \
                next(i for i in range(1, 65535) if i not in used)
            self.pairs[mac] = bid
            self.pairs_dirty = True
            if mac in self.unknown_macs:
                self.unknown_macs.remove(mac)
        p = self.players.get(bid)
        self.send({"cmd": "assign", "mac": mac, "bid": bid, "color": p.color if p else "#FFFFFF"})

    # ------------------------------------------------------------------ quiz
    def load_quiz(self, quiz: dict) -> list[str]:
        self.quiz = quiz
        self.settings, warnings = settings_mod.resolve(quiz.get("settings"))
        self.pos = None
        self.mode = None
        self.played = []
        self.phase = "lobby"
        self.paused = False
        self.reset_lights()
        self.changed(save=True)
        return warnings

    def start_question(self, pos: tuple[int, int]) -> None:
        self.pos = pos
        q = self.question()
        self.phase = "question"
        self.seen_presses = {k for k in self.seen_presses if not k[1]}   # older rounds are over
        self.mode = make_mode(self, q)
        self.mode.start(self.now())
        if not self.mode.round_id:          # not armed yet (host opens the buzzers): clear the last question's lights
            self.reset_lights()
        self.changed(save=True)

    def end_question(self) -> None:
        """Called by modes when the question is decided (or skipped)."""
        q = self.question()
        if q and q["id"] not in self.played:
            self.played.append(q["id"])
        self.phase = "reveal"
        self.changed(save=True)

    def after_reveal(self) -> None:
        nxt = self.next_pos()
        when = self.settings["scoreboard_when"]
        end_of_round = nxt is None or (self.pos is not None and nxt[0] != self.pos[0])
        if nxt is None or when == "after_question" or (when == "after_round" and end_of_round):
            self.phase = "scores"
            self.reset_lights()
            self.changed()
        else:
            self.start_question(nxt)

    # ------------------------------------------------------------------ commands
    def handle(self, cmd: str, args: dict | None = None, source: str = "host") -> dict:
        args = dict(args or {})
        spec = COMMANDS.get(cmd)
        if spec is None:
            raise CommandError(f"unknown command '{cmd}'")
        if spec.get("dev") and not self.dev:
            raise CommandError(f"'{cmd}' is only available in dev mode")
        check_args(cmd, args)
        fn = getattr(self, "cmd_" + cmd, None)
        if fn is None:
            raise CommandError(f"'{cmd}' is handled by the hub, not the engine")
        result = fn(**args) or {}
        self.changed()
        return {"ok": True, **result}

    def _need_quiz(self):
        if self.quiz is None:
            raise CommandError("no quiz loaded")

    def cmd_start(self):
        self._need_quiz()
        if self.phase != "lobby":
            raise CommandError("start only works in the lobby")
        if not self.players:
            raise CommandError("no players have joined yet")
        nxt = self.next_pos()
        if nxt is None:
            raise CommandError("the quiz has no questions left")
        self.start_question(nxt)

    def cmd_next(self):
        """One button for the whole show (presenter remote): moves the show one step on."""
        self._need_quiz()
        if self.paused:
            raise CommandError("the game is paused")
        if self.phase == "lobby":
            return self.cmd_start()
        if self.phase == "question":
            self.mode.reveal(self.now())
            return
        if self.phase == "reveal":
            self.after_reveal()
            return
        if self.phase == "scores":
            nxt = self.next_pos()
            if nxt is None:
                self.phase = "finished"
                self.reset_lights()
                self.changed(save=True)
            else:
                self.start_question(nxt)
            return
        raise CommandError("the quiz is finished")

    def _in_question(self):
        if self.phase != "question" or self.mode is None:
            raise CommandError("no question is running")
        if self.paused:
            raise CommandError("the game is paused")

    def cmd_open_buzzers(self):
        self._in_question()
        self.mode.open_buzzers(self.now())

    def cmd_judge_right(self):
        self._in_question()
        self.mode.judge(True, self.now())

    def cmd_judge_wrong(self):
        self._in_question()
        self.mode.judge(False, self.now())

    def cmd_reveal(self):
        self._in_question()
        self.mode.reveal(self.now())

    def cmd_skip(self):
        self._in_question()
        self.mode.skip(self.now())

    def cmd_show_scores(self):
        self._need_quiz()
        if self.phase == "question":
            raise CommandError("finish the question first")
        if self.phase in ("reveal", "lobby"):
            self.phase = "scores"
            self.reset_lights()

    def cmd_goto(self, round: int, question: int):
        self._need_quiz()
        if self.phase == "question":
            raise CommandError("finish the question first")
        if (round, question) not in self.all_positions():
            raise CommandError("no such question")
        self.start_question((round, question))

    def cmd_lobby(self):
        self._need_quiz()
        if self.phase == "question":
            raise CommandError("finish the question first")
        self.phase = "lobby"
        self.reset_lights()

    def cmd_new_game(self):
        """Same quiz, same players, scores to zero, back to the lobby."""
        self._need_quiz()
        for p in self.players.values():
            p.score = 0
        self.score_log = []
        self.load_quiz(self.quiz)

    def cmd_pause(self):
        if self.paused:
            return
        self.paused = True
        self.pause_started = self.now()
        if self.phase == "question" and self.mode:
            self.mode.pause(self.now())

    def cmd_resume(self):
        if not self.paused:
            return
        self.paused = False
        if self.phase == "question" and self.mode:
            self.mode.resume(self.now(), self.now() - self.pause_started)

    def _player(self, player: int) -> Player:
        p = self.players.get(player)
        if p is None:
            raise CommandError(f"Player {player} isn't in the game.")
        return p

    def cmd_adjust_score(self, player: int, delta: int):
        self._player(player)
        self.add_points(player, delta, "host")

    def cmd_set_score(self, player: int, score: int):
        p = self._player(player)
        self.add_points(player, score - p.score, "host")

    def cmd_rename_player(self, player: int, name: str):
        p = self._player(player)
        name = " ".join(name.split())[:20]
        if not name:
            raise CommandError("Type a name first.")
        p.name = name
        p.named = True
        self.save_needed = True

    def cmd_add_player(self, player: int):
        self.add_player(player)

    def cmd_remove_player(self, player: int):
        self._player(player)
        del self.players[player]
        self.save_needed = True

    def cmd_mute(self, on: bool):
        self.sound["muted"] = on

    def cmd_play_sound(self):
        q = self.question()
        if self.phase not in ("question", "reveal") or not q or not q.get("sound"):
            raise CommandError("this question has no sound")
        self.sound["replay"] = self.sound.get("replay", 0) + 1     # the show plays the clip when this goes up

    def cmd_pair_mode(self, on: bool):
        self.pair_open = on
        self.send({"cmd": "pair_mode", "on": on, "s": 120})

    def cmd_identify(self, player: int):
        self.send({"cmd": "identify", "to": [player]})

    def cmd_sim_press(self, player: int, btn: str = "dome", t_us: int | None = None):
        """Dev only: pretend a buzzer press (for page tests without a radio)."""
        mac = self.mac_of(player)
        if mac is None:
            mac = "SIM:%04X" % player
            self.pairs[mac] = player
        live = self.phase == "question" and self.mode is not None and self.mode.round_id
        rnd = self.mode.round_id if live else 0
        if t_us is None and live:
            t_us = int(max(0.0, self.now() - self.mode.armed_at) * 1e6)
        self._sim_no = getattr(self, "_sim_no", 0) + 1
        self.radio_event({"ev": "press", "bid": player, "mac": mac, "round": rnd, "btn": btn,
                          "t_us": t_us if live else None, "press_no": self._sim_no})

    # ------------------------------------------------------------------ radio events
    def radio_event(self, ev: dict) -> None:
        """Events from the hub radio, in PROTOCOL.md part A form (the link layer passes them on as they are),
        plus two link events: {"ev":"link_down","error":...} and "hello" gets "new_boot": true/false."""
        kind = ev.get("ev")
        now = self.now()
        if kind == "link_down":
            if self.radio["connected"] or self.radio["error"] != ev.get("error"):
                self.radio.update(connected=False, error=ev.get("error") or "radio lost")
                self.changed()
            return
        self.radio["last_line"] = now
        if kind == "hello":
            self.radio.update(connected=True, fw=ev.get("fw"), proto=ev.get("proto"), error=None)
            if ev.get("new_boot", True):
                # press_no of round-0 presses starts again with each radio boot
                self.seen_presses = {k for k in self.seen_presses if k[1]}
            # (Re)connected: the radio may have restarted or missed commands while the link was down, so
            # learn the buzzers again, resend colors, and re-arm an open round with a NEW round number (A2).
            self.send({"cmd": "list"})
            for bid in list(self.players):
                self.send_color(bid)
            if self.phase == "question" and self.mode and not self.paused:
                self.mode.rearm(now)
            self.changed()
            return
        if kind == "hb":
            if not self.radio["connected"]:
                self.radio.update(connected=True, error=None)
                self.changed()
            return
        if kind == "delivery":
            more = ev.get("missing_more")       # count left out when the list was too long for one line
            more = more if isinstance(more, int) and not isinstance(more, bool) and more > 0 else 0
            self.last_delivery = {"id": ev.get("id"), "missing": list(ev.get("missing") or []), "more": more}
            if self.last_delivery["missing"] or more:
                self.changed()
            return
        if kind == "pair_req":
            self._pair_request(ev)
            self.changed()
            return
        if kind not in ("press", "status", "buzzer", "buzzer_lost", "buzzer_back", "assigned"):
            return                                     # unknown or diagnostic events: ignored
        bid = self._known_bid(ev)
        if bid is None:
            return
        if kind == "buzzer_lost":
            b = self.buzzers.get(bid)
            if b and b.connected:
                b.connected = False
                self.changed()
            return
        b = self._buzzer(bid, ev.get("mac", ""), now)
        if kind in ("status", "buzzer"):
            for src, dst in (("bat_pct", "battery"), ("bat_mv", "mv"), ("rssi", "rssi"), ("fw", "fw")):
                if ev.get(src) is not None:
                    setattr(b, dst, ev[src])
            if self.settings["join_mode"] == "fixed_numbers" and bid not in self.players:
                self.add_player(bid)
        elif kind == "assigned" and bid in self.players:
            pass
        elif kind == "press":
            self._press(bid, ev, now)
        self.changed()

    def _known_bid(self, ev: dict) -> int | None:
        """The Pi's pairing table decides who a buzzer is (A6: ignore MACs we don't know)."""
        mac = str(ev.get("mac", "")).upper()
        if mac and mac in self.pairs:
            return self.pairs[mac]
        if mac and mac not in self.unknown_macs and len(self.unknown_macs) < 50:
            self.unknown_macs.append(mac)
            self.changed()
        return None

    def _buzzer(self, bid: int, mac: str, now: float) -> Buzzer:
        b = self.buzzers.get(bid)
        if b is None:
            b = self.buzzers[bid] = Buzzer(id=bid)
        if mac:
            b.mac = mac.upper()
        b.connected = True
        b.last_seen = now
        return b

    def _press(self, bid: int, ev: dict, now: float) -> None:
        # No doubles (A5): the same (mac, round, press_no) may come twice after a radio restart.
        key = (str(ev.get("mac", "")).upper(), ev.get("round") or 0, ev.get("press_no"))
        if ev.get("press_no") is not None:
            if key in self.seen_presses:
                return
            if len(self.seen_presses) > 20000:
                self.seen_presses.clear()
            self.seen_presses.add(key)
        if bid not in self.players:
            if self.phase == "lobby":
                self.add_player(bid)
            elif bid not in self.join_waiting:
                self.join_waiting.append(bid)
            return
        if self.paused or self.phase != "question" or self.mode is None:
            return
        rnd = ev.get("round") or 0
        if rnd == 0:
            return                      # press while nothing is armed (A5): only used for joining
        t_us = ev.get("t_us")
        self.mode.on_press(bid, ev.get("btn", "dome"), int(t_us) if t_us is not None else None,
                           ev.get("press_no"), rnd, now)

    # ------------------------------------------------------------------ time
    def tick(self) -> None:
        now = self.now()
        # radio and buzzer timeouts
        if self.radio["connected"] and self.radio["last_line"] and now - self.radio["last_line"] > self.radio_timeout_s:
            self.radio.update(connected=False, error="no heartbeat")
            self.changed()
        for b in self.buzzers.values():
            if b.connected and now - b.last_seen > self.buzzer_timeout_s:
                b.connected = False
                self.changed()
        if not self.paused and self.phase == "question" and self.mode:
            self.mode.tick(now)

    # ------------------------------------------------------------------ output
    def snapshot(self, role: str = "show") -> dict:
        now = self.now()
        host = role == "host"
        q = self.question()
        revealed = self.phase in ("reveal", "scores", "finished")
        quiz_info = None
        if self.quiz:
            quiz_info = {"id": self.quiz.get("_id"), "title": self.quiz["title"],
                         "rounds": [{"title": r["title"], "questions": len(r["questions"])} for r in self.quiz["rounds"]]}
            if self.pos:
                ri, qi = self.pos
                quiz_info.update(round_index=ri, question_index=qi,
                                 round_title=self.quiz["rounds"][ri]["title"])
        qd = None
        if q is not None:
            qd = {"id": q["id"], "type": q["type"], "text": q["text"], "picture": q.get("picture"),
                  "sound": q.get("sound"), "options": q.get("options"),
                  "points": self.mode.points_label() if self.mode else None}
            if host or revealed:
                qd["correct"] = q.get("correct")
                qd["answer"] = q.get("answer")
            if host:
                qd["notes"] = q.get("notes", "")
        players = []
        for pid in self.player_ids():
            d = self.players[pid].public()
            b = self.buzzers.get(pid)
            d["connected"] = b.connected if b else False
            d["battery"] = b.battery if b else None
            players.append(d)
        snap = {
            "v": self.version, "role": role, "phase": self.phase, "paused": self.paused,
            "quiz": quiz_info, "question": qd,
            "mode": self.mode.snapshot(role, now) if (self.mode and self.phase in ("question", "reveal")) else None,
            "players": players,
            "ranking": [p["id"] for p in sorted(players, key=lambda p: (-p["score"], p["slot"]))],
            "radio": {"connected": self.radio["connected"], "fw": self.radio["fw"], "error": self.radio["error"]},
            "buzzers_connected": sum(1 for b in self.buzzers.values() if b.connected),
            "theme": self.settings.get("theme", "primetime"),
            "join_mode": self.settings.get("join_mode", "press_to_join"),
            "host_url": self.host_url,
            "sound": {"on": self.settings.get("sounds", True) and not self.sound["muted"],
                      "muted": self.sound["muted"],
                      "volume": self.settings.get("volume", 80), "replay": self.sound.get("replay", 0)},
        }
        if host:
            snap["buzzers"] = [self.buzzers[b].public(now) for b in sorted(self.buzzers)]
            snap["join_waiting"] = list(self.join_waiting)
            snap["pairing_open"] = self.pairing_open()
            snap["paired"] = len(self.pairs)
            snap["unknown_buzzers"] = list(self.unknown_macs)
            snap["not_confirmed"] = list(self.last_delivery["missing"]) if self.last_delivery else []
            snap["not_confirmed_more"] = self.last_delivery.get("more", 0) if self.last_delivery else 0
            snap["settings"] = dict(self.settings)
            snap["next"] = self._next_label()
        return snap

    def _next_label(self) -> str:
        return {"lobby": "Start the quiz", "question": "Reveal the answer", "reveal": "Continue",
                "scores": "Next question", "finished": "Quiz finished"}.get(self.phase, "")

    # ------------------------------------------------------------------ save / resume
    def save_data(self) -> dict:
        """What survives a power cut: players, scores, and which question to play next."""
        resume_pos = self.pos if self.phase == "question" else self.next_pos() if self.pos else None
        if self.phase == "finished":
            resume_pos = None
        return {"format": 1, "quiz_id": self.quiz.get("_id") if self.quiz else None,
                "phase": self.phase, "resume_pos": list(resume_pos) if resume_pos else None,
                "players": [vars(p).copy() for p in self.players.values()],
                "played": list(self.played), "round_counter": self.round_counter,
                "score_log": self.score_log[-500:]}

    def restore(self, data: dict) -> None:
        """Load a save made by save_data (the quiz must already be loaded). Lands on the scoreboard."""
        self.players = {}
        for pd in data.get("players", []):
            p = Player(**{k: pd[k] for k in ("id", "name", "color", "color_name", "slot", "named", "score") if k in pd})
            self.players[p.id] = p
        self.played = list(data.get("played", []))
        self.round_counter = int(data.get("round_counter", 0))
        self.score_log = list(data.get("score_log", []))
        rp = data.get("resume_pos")
        self.mode = None
        if data.get("phase") == "finished":
            self.phase = "finished"
        elif rp and tuple(rp) in self.all_positions():
            allp = self.all_positions()
            i = allp.index(tuple(rp))
            self.pos = allp[i - 1] if i > 0 else None   # so "next" plays resume_pos
            self.phase = "scores" if self.pos else "lobby"
        else:
            self.phase = "lobby"
        for bid in list(self.players):
            self.send_color(bid)
        self.changed()

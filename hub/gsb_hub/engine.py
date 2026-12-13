"""Game engine: the one place where game state changes.

Pure logic: no files, no network, no threads. Time comes from an injected clock (seconds, monotonic),
so tests drive it with a fake clock. Inputs: commands (handle), radio events (radio_event), time (tick).
Outputs: snapshot(role) for the pages, `outbox` with commands for the hub radio, `save_needed` flag.

Phases: lobby -> question -> reveal -> (scores) -> question ... -> finished
"""
from __future__ import annotations

import random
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
    team: int | None = None     # team index (0 = first team) when the quiz plays in teams

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "color": self.color, "color_name": self.color_name,
                "slot": self.slot, "named": self.named, "score": self.score, "team": self.team}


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
        self.speed: dict | None = None         # the running speed round: ri, total, ends_at, count, over
        self.auto_next_at: float | None = None  # speed round: when the next question comes by itself
        self._speed_resume = None               # (round index, seconds left) after a restart
        self.elim: dict | None = None           # the running elimination round: ri, lives, out, over, winners
        self._elim_resume = None
        self.lightning: dict | None = None      # the running lightning bonus: ri, who plays, pot, over
        self._lightning_resume = None
        self.round_counter = 0
        self.paused = False
        self.pause_started = 0.0
        self.radio = {"connected": False, "fw": None, "proto": None, "last_line": 0.0, "error": None, "port": None}
        self.range_test: dict | None = None    # the last / running range test (host page), see cmd_range_test
        self.sound = {"muted": False}
        self.score_log: list[dict] = []
        self.team_points: list[int] = [0, 0, 0, 0]   # team points not on a player (host +/-, A-D average / best)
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
        self.team_lights()

    def out_lights(self, only: list[int] | None = None) -> None:
        """Elimination: the buzzers of players who are out (and watch) go dark. Sent again after every arm and
        light reset, like the team lights (an arm resets every buzzer's lights)."""
        to = [pid for pid in sorted(self.benched()) if only is None or pid in only]
        if to:
            self.send({"cmd": "led", "to": to, "leds": [{"i": "dome", "fx": "off"}, {"i": "band", "fx": "off"}]})

    # ------------------------------------------------------------------ teams
    # Team score = the members' own scores + team_points (points given to the team as a whole). A player who
    # changes team takes their own points along.
    def teams(self) -> list[dict]:
        s = self.settings
        key = (s.get("teams"), s.get("team_names"), s.get("team_colors"))
        if getattr(self, "_teams_key", None) != key:
            self._teams_key, self._teams = key, settings_mod.team_list(s)
        return self._teams

    def teams_on(self) -> bool:
        return len(self.teams()) >= 2

    def team_of(self, pid: int) -> int | None:
        p = self.players.get(pid)
        return p.team if (p is not None and self.teams_on()) else None

    def team_members(self, t: int) -> list[int]:
        return [pid for pid in self.player_ids() if self.players[pid].team == t]

    def team_score(self, t: int) -> int:
        return sum(self.players[pid].score for pid in self.team_members(t)) + self.team_points[t]

    def add_team_points(self, t: int, delta: int, reason: str) -> None:
        if delta == 0 or not 0 <= t < len(self.teams()):
            return
        self.team_points[t] += delta
        q = self.question()
        self.score_log.append({"team": t, "delta": delta, "reason": reason, "question": q["id"] if q else None})
        self.save_needed = True

    def smallest_team(self) -> int:
        n = len(self.teams())
        sizes = [len(self.team_members(t)) for t in range(n)]
        return sizes.index(min(sizes))

    def fix_teams(self) -> None:
        """Every player in a team that exists (after a quiz with other team rules was loaded)."""
        if not self.teams_on():
            return
        n = len(self.teams())
        for pid in self.player_ids():
            p = self.players[pid]
            if p.team is None or not 0 <= p.team < n:
                p.team = None
                p.team = self.smallest_team()

    def team_lights(self, only: list[int] | None = None) -> None:
        """The glow band in the team color (PROTOCOL.md A4.2: a band set on its own stays until the next `arm`,
        so this is sent again after every arm and light reset). In the lobby with team_pick = buttons, the A-D
        buttons show the team colors to pick from."""
        self._team_band(only)
        if self.elim is not None:
            self.out_lights(only)            # after the team band: a player who is out stays dark

    def _team_band(self, only: list[int] | None) -> None:
        teams = self.teams()
        if len(teams) < 2:
            return
        for t in teams:
            to = [pid for pid in self.team_members(t["index"]) if only is None or pid in only]
            if to:
                self.send({"cmd": "led", "to": to, "leds": [{"i": "band", "c": t["color"], "fx": "solid"}]})
        if self.phase == "lobby" and self.settings["team_pick"] == "buttons":
            self.send({"cmd": "led", "to": "all" if only is None else list(only),
                       "leds": [{"i": "ABCD"[t["index"]], "c": t["color"], "fx": "solid"} for t in teams]})

    def _need_teams(self):
        if not self.teams_on():
            raise CommandError("This quiz doesn't play in teams (set Teams in the quiz settings).")

    def _team_index(self, team: int) -> int:
        if not 0 <= team < len(self.teams()):
            raise CommandError(f"There is no team {team + 1}.")
        return team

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
        if self.round_time_over() or self.round_decided():
            # the speed round's clock ran out, the elimination has its winner, the lightning bonus is over:
            # the round's other questions are skipped
            return next((p for p in allp if p[0] > self.pos[0]), None)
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
        if self.teams_on():
            p.team = self.smallest_team()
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

    def send_color(self, bid: int, team_light: bool = True) -> None:
        """Player color on the dome when idle: PROTOCOL.md `assign` carries it (same bid again)."""
        mac = self.mac_of(bid)
        p = self.players.get(bid)
        if mac and p:
            self.send({"cmd": "assign", "mac": mac, "bid": bid, "color": p.color})
            if team_light:
                self.team_lights(only=[bid])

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
        self.speed = None
        self.elim = None
        self.lightning = None
        self.auto_next_at = None
        self.played = []
        self.phase = "lobby"
        self.paused = False
        self.fix_teams()
        self.reset_lights()
        self.changed(save=True)
        return warnings

    def round_settings(self, ri: int) -> dict:
        """The quiz settings with this round's own rules on top (a round may change e.g. points or timers)."""
        own = self.quiz["rounds"][ri].get("settings") if self.quiz else None
        return settings_mod.apply_round_kind(settings_mod.resolve_round(self.settings, own)[0]) if own else self.settings

    def round_kind(self, ri: int) -> str:
        return self.round_settings(ri)["round_kind"]

    def active_settings(self) -> dict:
        """The rules for the current question (its round's settings), or the quiz settings outside a question."""
        if self.quiz is not None and self.pos is not None:
            return self.round_settings(self.pos[0])
        return self.settings

    def start_question(self, pos: tuple[int, int]) -> None:
        self.pos = pos
        q = self.question()
        self.phase = "question"
        self.auto_next_at = None
        self.seen_presses = {k for k in self.seen_presses if not k[1]}   # older rounds are over
        kind = self.round_kind(pos[0])
        if kind == "speed":
            self._speed_question(pos[0])
            q = dict(q, time=None, points=None)    # in a speed round the round's time and points count
        else:
            self.speed = None
        if kind == "elimination":
            self._elim_question(pos[0])
        else:
            self.elim = None
        if kind == "lightning":
            self._lightning_question(pos[0])
            q = dict(q, time=None)                 # in a lightning bonus the round's time counts
        else:
            self.lightning = None
        self.mode = make_mode(self, q, kind)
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
        if self.in_speed_round():                 # speed round: the next question comes by itself
            self.auto_next_at = self.now() + self.active_settings()["speed_auto_reveal_s"]
        raw = self.next_pos()
        last_of_round = raw is None or raw[0] != self.pos[0]
        if self.in_elimination() and not self.elim["over"]:
            self._elim_check_end(force=last_of_round)
        lt = self.lightning if self.in_lightning() else None
        if lt and not lt["over"] and lt["started"] and last_of_round:
            self._lightning_finish("won")         # the round has no more questions: the pot is won
        if lt and not lt["over"] and lt["started"] and self.active_settings()["lightning_auto_next_s"]:
            self.auto_next_at = self.now() + self.active_settings()["lightning_auto_next_s"]
        self.changed(save=True)

    # ------------------------------------------------------------------ speed round
    # One clock for the whole round (speed_round_s). Questions follow each other by themselves; when the clock runs
    # out the question on screen ends (a player who is answering may finish) and the scoreboard shows.
    def in_speed_round(self) -> bool:
        return bool(self.speed and self.pos and self.speed["ri"] == self.pos[0])

    def round_time_over(self) -> bool:
        return self.in_speed_round() and self.speed["over"]

    def _speed_question(self, ri: int) -> None:
        sp = self.speed
        if not sp or sp["ri"] != ri or sp["over"]:
            total = self.round_settings(ri)["speed_round_s"]
            left = total
            resume = getattr(self, "_speed_resume", None)
            if resume and resume[0] == ri:
                left = max(1.0, min(total, resume[1]))     # after a restart: the time that was left
            self._speed_resume = None
            sp = self.speed = {"ri": ri, "total": total, "ends_at": self.now() + left, "count": 0, "over": False}
        sp["count"] += 1

    def _speed_left(self, now: float) -> float:
        sp = self.speed
        ref = self.pause_started if self.paused else now
        return 0.0 if sp["over"] else max(0.0, sp["ends_at"] - ref)

    def _speed_tick(self, now: float) -> None:
        sp = self.speed
        if not sp["over"] and now >= sp["ends_at"]:
            sp["over"] = True
            self.changed()
            if self.phase == "question" and self.mode and self.in_speed_round():
                self.mode.round_time_up(now)

    # ------------------------------------------------------------------ elimination round
    # Every player starts the round with `lives`. A wrong answer (or, with lose_life_on = wrong_or_no_answer, no
    # answer to an A-D question) costs a life; at 0 the player is out (with out_players_watch: not armed, buzzer
    # dark). When a question would knock out everyone still in, nobody loses a life. The round ends when one player
    # (in teams: one team) is left, or after its questions (elimination_end); the most lives left wins and gets
    # elimination_win_points. Lives are per player also in teams.
    def in_elimination(self) -> bool:
        return bool(self.elim and self.pos and self.elim["ri"] == self.pos[0])

    def _elim_question(self, ri: int) -> None:
        e = self.elim
        if not e or e["ri"] != ri or e["over"]:
            start = self.round_settings(ri)["lives"]
            lives = {pid: start for pid in self.player_ids()}
            resume = self._elim_resume
            if resume and resume.get("ri") == ri:     # after a restart: the lives as they were
                lives = {pid: max(0, min(9, int((resume.get("lives") or {}).get(str(pid), 0))))
                         for pid in self.player_ids()}
            self._elim_resume = None
            out = [pid for pid, n in lives.items() if n == 0]
            e = self.elim = {"ri": ri, "start": start, "lives": lives, "out": out, "over": False,
                             "winners": [], "win_teams": []}
        e["lost_now"] = []
        e["saved"] = False

    def benched(self) -> set:
        """Players who are out of the elimination round and only watch: not armed, presses ignored."""
        e = self.elim
        if e is None or e["over"] or not self.in_elimination() or not self.active_settings()["out_players_watch"]:
            return set()
        return {pid for pid in self.players if e["lives"].get(pid, 0) <= 0}

    def alive(self) -> list[int]:
        e = self.elim
        return [pid for pid in self.player_ids() if e["lives"].get(pid, 0) > 0]

    def standing(self) -> int:
        """How many players (in teams: teams) are still in."""
        alive = self.alive()
        if self.teams_on():
            return len({self.players[pid].team for pid in alive})
        return len(alive)

    def lose_lives(self, pids: list[int]) -> None:
        """A wrong answer (or no answer) in an elimination round: one life less each. Nothing outside one."""
        if not self.in_elimination() or self.elim["over"]:
            return
        e = self.elim
        alive = self.alive()
        hit = [pid for pid in dict.fromkeys(pids) if e["lives"].get(pid, 0) > 0]
        if not hit:
            return
        if set(alive) <= set(hit) and all(e["lives"][pid] == 1 for pid in alive):
            e["saved"] = True                     # everyone still in would be out at once: nobody loses a life
            self.changed(save=True)
            return
        newly_out = []
        for pid in hit:
            e["lives"][pid] -= 1
            e["lost_now"].append(pid)
            if e["lives"][pid] == 0:
                e["out"].append(pid)
                newly_out.append(pid)
        if newly_out:
            self.out_lights(newly_out)
        self.changed(save=True)

    def _elim_check_end(self, force: bool = False) -> None:
        e = self.elim
        if e is None or e["over"]:
            return
        if force or (self.active_settings()["elimination_end"] == "last_one" and self.standing() <= 1):
            self._elim_finish()

    def _elim_finish(self) -> None:
        """The round is decided: the most lives left wins (the last one standing has the only lives left)."""
        e = self.elim
        e["over"] = True
        pts = self.active_settings()["elimination_win_points"]
        lives = e["lives"]
        if self.teams_on():
            totals = {t["index"]: sum(lives.get(pid, 0) for pid in self.team_members(t["index"])) for t in self.teams()}
            best = max(totals.values(), default=0)
            e["win_teams"] = [t for t, n in totals.items() if n == best and best > 0]
            e["winners"] = [pid for pid in self.alive() if self.players[pid].team in e["win_teams"]]
            for t in e["win_teams"]:
                self.add_team_points(t, pts, "last one standing")
        else:
            best = max((lives.get(pid, 0) for pid in self.player_ids()), default=0)
            e["winners"] = [pid for pid in self.player_ids() if best > 0 and lives.get(pid, 0) == best]
            for pid in e["winners"]:
                self.add_points(pid, pts, "last one standing")
        self.changed(save=True)

    def cmd_adjust_lives(self, player: int, delta: int):
        self._player(player)
        if not self.in_elimination() or self.elim["over"]:
            raise CommandError("Lives only count while an elimination round is running.")
        e = self.elim
        old = e["lives"].get(player, 0)
        new = max(0, min(9, old + delta))
        if new == old:
            return
        e["lives"][player] = new
        if new == 0 and player not in e["out"]:
            e["out"].append(player)
            self.out_lights([player])
        elif old == 0 and new > 0:                   # brought back: the buzzer's normal look again
            if player in e["out"]:
                e["out"].remove(player)
            self.send({"cmd": "led", "to": [player], "leds": [{"i": "dome", "fx": "auto"}, {"i": "band", "fx": "auto"}]})
            self.team_lights(only=[player])
        self.save_needed = True

    def _elim_snapshot(self) -> dict:
        e, s = self.elim, self.active_settings()
        ids = self.player_ids()
        return {"lives": {str(pid): e["lives"].get(pid, 0) for pid in ids}, "start": e["start"],
                "out": [pid for pid in e["out"] if pid in self.players], "over": e["over"],
                "winners": [pid for pid in e["winners"] if pid in self.players], "win_teams": list(e["win_teams"]),
                "lost_now": [pid for pid in e["lost_now"] if pid in self.players], "saved": e["saved"],
                "left": self.standing(), "end": s["elimination_end"], "watch": s["out_players_watch"],
                "points": s["elimination_win_points"], "by_team": self.teams_on()}

    # ------------------------------------------------------------------ lightning bonus
    # One player (in teams: one team) plays the round's questions alone for a pot (see modes/lightning.py).
    def in_lightning(self) -> bool:
        return bool(self.lightning and self.pos and self.lightning["ri"] == self.pos[0])

    def _leader(self) -> tuple[int | None, int | None]:
        """(player, team) with the most points now: the leading team when the quiz plays in teams."""
        if self.teams_on():
            teams = [t["index"] for t in self.teams() if self.team_members(t["index"])]
            if not teams:
                return None, None
            return None, max(teams, key=lambda t: (self.team_score(t), -t))
        ids = self.player_ids()
        if not ids:
            return None, None
        return max(ids, key=lambda pid: (self.players[pid].score, -self.players[pid].slot)), None

    def _lightning_question(self, ri: int) -> None:
        lt = self.lightning
        if not lt or lt["ri"] != ri or lt["over"]:
            s = self.round_settings(ri)
            n = min(s["lightning_questions"], len(self.quiz["rounds"][ri]["questions"]))
            lt = self.lightning = {"ri": ri, "player": None, "team": None, "pot": 0, "right": 0, "asked": 0,
                                   "count": 0, "questions": n, "over": False, "result": None, "started": False,
                                   "awarded": 0, "last": None}
            resume = self._lightning_resume
            self._lightning_resume = None
            if resume and resume.get("ri") == ri:     # after a restart: the bonus goes on where it was
                for k in ("player", "team", "pot", "right", "asked", "count", "started"):
                    if k in resume:
                        lt[k] = resume[k]
            elif s["lightning_player"] == "leader":
                lt["player"], lt["team"] = self._leader()
        lt["count"] += 1
        lt["last"] = None

    def lightning_players(self) -> list[int]:
        lt = self.lightning
        if not lt:
            return []
        if lt["team"] is not None:
            return self.team_members(lt["team"]) if self.teams_on() else []
        return [lt["player"]] if lt["player"] in self.players else []

    def lightning_answer(self, right: bool) -> None:
        lt = self.lightning
        if not lt or lt["over"]:
            return
        s = self.active_settings()
        lt["asked"] += 1
        lt["last"] = "right" if right else "wrong"
        if not right:
            self._lightning_finish("kept" if s["lightning_wrong"] == "keep_pot" else "lost")
            return
        lt["right"] += 1
        lt["pot"] = s["lightning_start_pot"] if lt["right"] == 1 else lt["pot"] * 2
        if lt["asked"] >= lt["questions"]:
            self._lightning_finish("won")
        self.changed(save=True)

    def _lightning_finish(self, result: str) -> None:
        lt = self.lightning
        lt["over"] = True
        lt["result"] = result
        pts = lt["pot"] if result in ("won", "kept") else 0
        lt["awarded"] = pts
        if pts and lt["team"] is not None:
            self.add_team_points(lt["team"], pts, "lightning bonus")
        elif pts:
            self.add_points(lt["player"], pts, "lightning bonus")
        self.changed(save=True)

    def cmd_lightning_pick(self, player: int | None = None, team: int | None = None):
        if not (self.phase == "question" and self.in_lightning() and self.mode and self.mode.state == "intro"):
            raise CommandError("Pick who plays first.")
        if self.teams_on():
            if team is None:
                raise CommandError("This quiz plays in teams: pick a team.")
            self.lightning.update(team=self._team_index(team), player=None)
        else:
            if player is None:
                raise CommandError("Pick a player.")
            self._player(player)
            self.lightning.update(player=player, team=None)

    def _lightning_snapshot(self) -> dict:
        lt, s = self.lightning, self.active_settings()
        start = s["lightning_start_pot"]
        return {"player": lt["player"] if lt["player"] in self.players else None, "team": lt["team"],
                "players": self.lightning_players(), "pot": lt["pot"],
                "next_pot": start if lt["right"] == 0 else lt["pot"] * 2, "right": lt["right"], "asked": lt["asked"],
                "count": lt["count"], "questions": lt["questions"], "over": lt["over"], "result": lt["result"],
                "started": lt["started"], "awarded": lt["awarded"], "last": lt["last"], "wrong": s["lightning_wrong"],
                "time_s": s["lightning_time_s"], "pick": s["lightning_player"],
                "ladder": [start * 2 ** i for i in range(lt["questions"])]}

    def round_decided(self) -> bool:
        """The elimination has its winner or the lightning bonus is over: the round's other questions are skipped."""
        return (self.in_elimination() and self.elim["over"]) or (self.in_lightning() and self.lightning["over"])

    def after_reveal(self) -> None:
        self.auto_next_at = None
        if self.in_elimination():
            self._elim_check_end()                # (the host may have taken lives after the reveal)
        if self.round_decided():                  # the winner / the bonus result, then the scoreboard
            self.phase = "scores"
            self.reset_lights()
            self.changed()
            return
        if self.in_lightning():                   # the bonus questions follow each other
            nxt = self.next_pos()
            if nxt is not None and nxt[0] == self.pos[0]:
                self.start_question(nxt)
                return
        if self.in_speed_round():
            nxt = self.next_pos()
            if self.speed["over"] or nxt is None or nxt[0] != self.pos[0]:
                self.speed["over"] = True             # the speed round is over: always the scoreboard
                self.phase = "scores"
                self.reset_lights()
                self.changed()
            else:
                self.start_question(nxt)
            return
        nxt = self.next_pos()
        when = self.active_settings()["scoreboard_when"]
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
            self.mode.next_step(self.now())       # usually the reveal (a final wager first shows the question)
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
        self.team_points = [0, 0, 0, 0]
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
        took = self.now() - self.pause_started
        if self.speed and not self.speed["over"]:
            self.speed["ends_at"] += took             # the round clock stood still
        if self.auto_next_at is not None:
            self.auto_next_at += took
        if self.phase == "question" and self.mode:
            self.mode.resume(self.now(), took)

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

    def cmd_set_team(self, player: int, team: int):
        self._need_teams()
        p = self._player(player)
        if self.phase == "question":
            raise CommandError("Finish the question first.")
        p.team = self._team_index(team)
        self.team_lights(only=[player])
        self.save_needed = True

    def cmd_shuffle_teams(self):
        self._need_teams()
        if self.phase == "question":
            raise CommandError("Finish the question first.")
        ids = self.player_ids()
        random.shuffle(ids)
        n = len(self.teams())
        start = random.randrange(n)           # which team gets the extra player when it doesn't divide evenly
        for i, pid in enumerate(ids):
            self.players[pid].team = (start + i) % n
        self.team_lights()
        self.save_needed = True

    def cmd_adjust_team_score(self, team: int, delta: int):
        self._need_teams()
        self.add_team_points(self._team_index(team), delta, "host")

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

    RANGE_KEEP = 30                     # range reports (1 per second) kept for the host page

    def cmd_range_test(self, buzzer: int, seconds: int = 30):
        """The radio pings one buzzer 20 times a second and reports once a second (PROTOCOL.md `range_test`).
        It fills the channel, so it is refused while a question is open."""
        if seconds <= 0:
            if self.range_test and self.range_test["running"]:
                self.range_test["running"] = False
                self.send({"cmd": "range_test", "bid": self.range_test["buzzer"], "s": 0})
            return
        if not 1 <= buzzer <= 65534 or (buzzer not in self.buzzers and buzzer not in self.pairs.values()):
            raise CommandError(f"buzzer {buzzer} is not paired")
        if self.phase == "question":
            raise CommandError("not during a question: the test fills the radio channel")
        seconds = min(seconds, 120)
        if self.range_test and self.range_test["running"] and self.range_test["buzzer"] != buzzer:
            self.send({"cmd": "range_test", "bid": self.range_test["buzzer"], "s": 0})
        now = self.now()
        self.range_test = {"buzzer": buzzer, "running": True, "seconds": seconds, "started": now,
                           "until": now + seconds + 2.0, "reports": []}   # +2 s: the last report comes after the end
        self.send({"cmd": "range_test", "bid": buzzer, "s": seconds})

    def _range_report(self, ev: dict, now: float) -> None:
        rt = self.range_test
        if rt is None or ev.get("bid") != rt["buzzer"]:
            return

        def num(key):
            v = ev.get(key)
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        rep = {k: num(k) for k in ("rssi", "rssi_b", "loss_pct", "rssi_min", "rssi_avg")}
        if rep["rssi_min"] is None and rep["rssi_avg"] is None and "rssi_min" in ev:
            rep["rssi"] = rep["rssi_b"] = None          # no answer this second: rssi/rssi_b are old values
        rt["reports"].append(rep)
        del rt["reports"][:-self.RANGE_KEEP]
        self.changed()

    def _range_snapshot(self, now: float) -> dict | None:
        rt = self.range_test
        if rt is None:
            return None
        reps = rt["reports"]
        mins = [r["rssi_min"] for r in reps if r["rssi_min"] is not None]
        avgs = [r["rssi_avg"] for r in reps if r["rssi_avg"] is not None]
        losses = [r["loss_pct"] for r in reps if r["loss_pct"] is not None]
        return {"buzzer": rt["buzzer"], "running": rt["running"], "seconds": rt["seconds"],
                "s_left": max(0, int(round(rt["started"] + rt["seconds"] - now))) if rt["running"] else 0,
                "last": reps[-1] if reps else None, "reports": len(reps),
                "history": [r["rssi_avg"] for r in reps[-20:]],
                "worst_min": min(mins) if mins else None,
                "avg": int(round(sum(avgs) / len(avgs))) if avgs else None,
                "loss_avg": int(round(sum(losses) / len(losses))) if losses else None,
                "has_min_avg": bool(mins or avgs)}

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
            self.radio.update(connected=True, fw=ev.get("fw"), proto=ev.get("proto"), error=None, port=ev.get("port"))
            if ev.get("new_boot", True):
                if self.range_test and self.range_test["running"]:
                    self.range_test["running"] = False      # the restarted radio forgot the test
                # press_no of round-0 presses starts again with each radio boot
                self.seen_presses = {k for k in self.seen_presses if k[1]}
            # (Re)connected: the radio may have restarted or missed commands while the link was down, so
            # learn the buzzers again, resend colors, and re-arm an open round with a NEW round number (A2).
            self.send({"cmd": "list"})
            for bid in list(self.players):
                self.send_color(bid, team_light=False)
            if self.phase == "question" and self.mode and not self.paused and self.mode.is_open():
                self.mode.rearm(now)          # (arm sends the team lights again)
            else:
                self.team_lights()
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
        if kind == "range":
            self._range_report(ev, now)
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
                self._pick_team(bid, ev.get("btn"))
            elif bid not in self.join_waiting:
                self.join_waiting.append(bid)
            return
        if self.phase == "lobby":
            self._pick_team(bid, ev.get("btn"))
            return
        if self.paused or self.phase != "question" or self.mode is None:
            return
        rnd = ev.get("round") or 0
        if rnd == 0:
            return                      # press while nothing is armed (A5): only used for joining
        t_us = ev.get("t_us")
        self.mode.on_press(bid, ev.get("btn", "dome"), int(t_us) if t_us is not None else None,
                           ev.get("press_no"), rnd, now)

    def _pick_team(self, bid: int, btn) -> None:
        """Lobby with team_pick = buttons: A-D picks the first to fourth team."""
        if not self.teams_on() or self.settings["team_pick"] != "buttons" or btn not in ("A", "B", "C", "D"):
            return
        t = "ABCD".index(btn)
        p = self.players.get(bid)
        if p is None or t >= len(self.teams()) or p.team == t:
            return
        p.team = t
        self.team_lights(only=[bid])
        self.changed(save=True)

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
        rt = self.range_test
        if rt and rt["running"]:
            if self.phase == "question":                 # a question started: free the radio channel
                self.cmd_range_test(rt["buzzer"], 0)
                self.changed()
            elif now >= rt["until"]:
                rt["running"] = False
                self.changed()
            elif int(rt["started"] + rt["seconds"] - now) != rt.get("_shown_left"):
                rt["_shown_left"] = int(rt["started"] + rt["seconds"] - now)   # countdown on the host page
                self.changed()
        if not self.paused and self.phase == "question" and self.mode:
            self.mode.tick(now)
        if not self.paused and self.speed is not None:
            self._speed_tick(now)
        if not self.paused and self.phase == "reveal" and self.auto_next_at is not None and now >= self.auto_next_at:
            self.auto_next_at = None             # speed round / lightning bonus: the next question by itself
            self.after_reveal()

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
                  "sound": q.get("sound"), "options": self.mode.options() if self.mode else q.get("options"),
                  "points": self.mode.points_label() if self.mode else None}
            if host or revealed:
                qd["correct"] = q.get("correct")
                qd["answer"] = q.get("answer")
                if self.mode:
                    qd.update(self.mode.answer_info())
            if host:
                qd["notes"] = q.get("notes", "")
            if self.mode and self.mode.hides_question() and not host:
                # final wager: while the players bet, the show knows only the category
                qd.update(text="", picture=None, sound=None, options=None)
            if self.mode and self.phase in ("question", "reveal") and self.mode.category() is not None:
                qd["category"] = self.mode.category()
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
            **self._teams_snapshot(),
            "radio": {"connected": self.radio["connected"], "fw": self.radio["fw"], "error": self.radio["error"]},
            "buzzers_connected": sum(1 for b in self.buzzers.values() if b.connected),
            "theme": self.settings.get("theme", "pixel"),
            "join_mode": self.settings.get("join_mode", "press_to_join"),
            "host_url": self.host_url,
            "sound": {"on": self.settings.get("sounds", True) and not self.sound["muted"],
                      "muted": self.sound["muted"],
                      "volume": self.settings.get("volume", 80), "replay": self.sound.get("replay", 0)},
        }
        if self.speed and self.pos and self.speed["ri"] == self.pos[0] and self.phase in ("question", "reveal", "scores"):
            left = int(round(self._speed_left(now) * 1000))
            snap["speed"] = {"left_ms": left, "total_ms": self.speed["total"] * 1000, "count": self.speed["count"],
                             "over": self.speed["over"]}
            if snap["mode"] is not None:
                snap["mode"]["speed_left_ms"] = left     # the pages count timers down from the mode's values
                snap["mode"]["speed_total_ms"] = self.speed["total"] * 1000
        if self.in_elimination() and self.phase in ("question", "reveal", "scores"):
            snap["elimination"] = self._elim_snapshot()
        if self.in_lightning() and self.phase in ("question", "reveal"):
            snap["lightning"] = self._lightning_snapshot()
        if self.phase in ("scores", "lobby"):
            snap["next_round"] = self._next_round_info()
        if host:
            snap["buzzers"] = [self.buzzers[b].public(now) for b in sorted(self.buzzers)]
            snap["radio"]["port"] = self.radio.get("port")
            snap["range_test"] = self._range_snapshot(now)
            snap["join_waiting"] = list(self.join_waiting)
            snap["pairing_open"] = self.pairing_open()
            snap["paired"] = len(self.pairs)
            snap["unknown_buzzers"] = list(self.unknown_macs)
            snap["not_confirmed"] = list(self.last_delivery["missing"]) if self.last_delivery else []
            snap["not_confirmed_more"] = self.last_delivery.get("more", 0) if self.last_delivery else 0
            snap["next"] = self._next_label()
        return snap

    def _teams_snapshot(self) -> dict:
        """teams: None when everyone plays alone; else name, color, score and members (by join order) per team."""
        teams = self.teams()
        if len(teams) < 2:
            return {"teams": None, "team_ranking": None}
        out = []
        for t in teams:
            members = sorted(self.team_members(t["index"]), key=lambda pid: self.players[pid].slot)
            out.append({**t, "score": self.team_score(t["index"]), "members": members})
        ranking = [t["index"] for t in sorted(out, key=lambda t: (-t["score"], t["index"]))]
        return {"teams": out, "team_ranking": ranking, "team_pick": self.settings["team_pick"]}

    def _next_round_info(self) -> dict | None:
        """The round that the next "next" starts, when it is a special kind (the scoreboard announces it)."""
        nxt = self.next_pos()
        if nxt is None or (self.pos is not None and nxt[0] == self.pos[0]):
            return None
        s = self.round_settings(nxt[0])
        kind = s["round_kind"]
        if kind == "normal":
            return None
        info = {"title": self.quiz["rounds"][nxt[0]]["title"], "kind": kind,
                "seconds": s["speed_round_s"] if kind == "speed" else None}
        if kind == "elimination":
            info["lives"] = s["lives"]
        if kind == "lightning":
            info["questions"] = min(s["lightning_questions"], len(self.quiz["rounds"][nxt[0]]["questions"]))
            info["player"], info["team"] = self._leader() if s["lightning_player"] == "leader" else (None, None)
        return info

    def _next_label(self) -> str:
        if self.phase == "question" and self.mode:
            return self.mode.next_label()
        if self.phase in ("reveal", "scores", "lobby"):
            if self.phase == "reveal" and self.in_speed_round() and not self.speed["over"]:
                nxt = self.next_pos()
                return "Next question now" if nxt and nxt[0] == self.pos[0] else "Scoreboard"
            if self.phase == "reveal" and self.in_elimination() and self.elim["over"]:
                return "Show the winner"
            if self.phase == "reveal" and self.in_lightning():
                nxt = self.next_pos()
                return "Next question now" if nxt and nxt[0] == self.pos[0] and not self.lightning["over"] else "Scoreboard"
            nxt = self.next_pos()
            start = {"speed": "Start the speed round", "elimination": "Start the elimination round",
                     "lightning": "Start the lightning bonus"}
            if nxt is not None and (self.pos is None or nxt[0] != self.pos[0]) and self.round_kind(nxt[0]) in start:
                if self.phase != "reveal" or self.active_settings()["scoreboard_when"] == "on_command":
                    return start[self.round_kind(nxt[0])]
        return {"lobby": "Start the quiz", "question": "Reveal the answer", "reveal": "Continue",
                "scores": "Next question", "finished": "Quiz finished"}.get(self.phase, "")

    # ------------------------------------------------------------------ save / resume
    def save_data(self) -> dict:
        """What survives a power cut: players, scores, and which question to play next."""
        resume_pos = self.pos if self.phase == "question" else self.next_pos() if self.pos else None
        if self.phase == "finished":
            resume_pos = None
        speed = None
        if self.speed and not self.speed["over"] and resume_pos and resume_pos[0] == self.speed["ri"]:
            speed = [self.speed["ri"], round(self._speed_left(self.now()), 1)]   # the speed round goes on after a restart
        elim = None
        if self.elim and not self.elim["over"] and resume_pos and resume_pos[0] == self.elim["ri"]:
            elim = {"ri": self.elim["ri"], "lives": {str(k): v for k, v in self.elim["lives"].items()}}
        lightning = None
        lt = self.lightning
        if lt and not lt["over"] and resume_pos and resume_pos[0] == lt["ri"]:
            lightning = {k: lt[k] for k in ("ri", "player", "team", "pot", "right", "asked", "started")}
            lightning["count"] = lt["count"] - (1 if self.phase == "question" else 0)   # the question plays again
        return {"format": 1, "quiz_id": self.quiz.get("_id") if self.quiz else None,
                "phase": self.phase, "resume_pos": list(resume_pos) if resume_pos else None, "speed_left": speed,
                "elimination": elim, "lightning": lightning,
                "players": [vars(p).copy() for p in self.players.values()],
                "played": list(self.played), "round_counter": self.round_counter,
                "team_points": list(self.team_points), "score_log": self.score_log[-500:]}

    def restore(self, data: dict) -> None:
        """Load a save made by save_data (the quiz must already be loaded). Lands on the scoreboard."""
        self.players = {}
        for pd in data.get("players", []):
            p = Player(**{k: pd[k] for k in ("id", "name", "color", "color_name", "slot", "named", "score", "team")
                          if k in pd})
            self.players[p.id] = p
        tp = data.get("team_points")
        self.team_points = [int(x) for x in tp][:4] + [0] * (4 - len(tp[:4])) if isinstance(tp, list) else [0, 0, 0, 0]
        self.fix_teams()
        self.played = list(data.get("played", []))
        self.round_counter = int(data.get("round_counter", 0))
        self.score_log = list(data.get("score_log", []))
        rp = data.get("resume_pos")
        self.mode = None
        self.speed = None
        self.auto_next_at = None
        self.elim = None
        self.lightning = None
        sl = data.get("speed_left")
        self._speed_resume = (int(sl[0]), float(sl[1])) if isinstance(sl, list) and len(sl) == 2 else None
        el, li = data.get("elimination"), data.get("lightning")
        self._elim_resume = el if isinstance(el, dict) and isinstance(el.get("lives"), dict) else None
        self._lightning_resume = li if isinstance(li, dict) else None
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
            self.send_color(bid, team_light=False)
        self.team_lights()
        self.changed()

"""Buzz-in (first to buzz). The Pi picks the winner from the radio's press times.

States: waiting (buzzers not open yet) -> open -> deciding (short window after the first press arrives)
        -> buzzed (someone answers, countdown) -> open again (wrong + others may buzz) ... -> done
Steal (wrong_answer = "steal_next"): after a wrong answer the next in line answers at once ("steal chance");
with nobody in line the buzzers open for the others and the first to buzz may steal. A right steal scores
steal_points_pct % of the points; after steal_tries wrong steals the question is over.
"""
from __future__ import annotations

from ..commands import CommandError
from .base import Mode, half_up


class BuzzMode(Mode):
    radio_mode = "buzz"
    feedback = "flash"

    def __init__(self, game, question):
        super().__init__(game, question)
        self.locked_out: list[int] = []
        self.presses: dict[int, float] = {}     # player -> press time (Pi clock) in this opening
        self.order: list[int] = []              # arrival order (tie breaker)
        self.decide_at = None
        self.winner = None
        self.queue: list[dict] = []
        self.countdown_end = None
        self.time_up = False
        self.open_deadline = None
        self.attempts: list[dict] = []          # {"player", "right"} (+ "steal": True)
        self.skipped = False
        self.countdown_total = None
        self.stealing = False                   # the one answering now is stealing
        self.steal_tries_left = None            # None = no steal started yet
        self.steal_from_team = None             # teams: the team whose wrong answer opened the steal

    def points(self) -> int:
        return self.q["points"] if self.q.get("points") is not None else self.s["buzz_points"]

    def points_label(self):
        return self.points()

    def steal_points(self) -> int:
        return half_up(self.points() * self.s["steal_points_pct"] / 100.0)

    def eligible(self) -> list[int]:
        out = self.game.benched()            # elimination: players who are out and watch can't buzz
        return [pid for pid in self.game.player_ids()
                if pid not in self.locked_out and pid not in out and not self.stolen_from(pid)]

    def stolen_from(self, pid) -> bool:
        """Teams: the team that answered wrong can't steal its own question back."""
        return self.steal_from_team is not None and self.game.team_of(pid) == self.steal_from_team

    # --- teams: one try per team (team_one_buzz), and the next in line / a steal is always another team ---------
    def team_one_buzz(self) -> bool:
        return self.game.teams_on() and self.s["team_one_buzz"]

    def lock_out(self, pid) -> None:
        """A player sits out the rest of the question; with one try per team, so does their whole team."""
        out = [pid]
        t = self.game.team_of(pid)
        if t is not None and self.team_one_buzz():
            out += self.game.team_members(t)
        for p in out:
            if p not in self.locked_out:
                self.locked_out.append(p)

    def arm_to(self):
        return self.eligible()

    # --- flow ------------------------------------------------------------------
    def start(self, now):
        if self.s["buzz_opens"] == "on_show":
            self.open(now)

    def open_buzzers(self, now):
        if self.state == "waiting":
            self.open(now)
        elif self.state != "open":
            raise CommandError("buzzers can't be opened now")

    def open(self, now):
        if not self.eligible() or self.game.round_time_over():     # (speed round: the clock has run out)
            self.finish()
            return
        self.presses, self.order = {}, []
        self.decide_at = None
        self.winner, self.queue = None, []
        self.countdown_end, self.time_up = None, False
        self.state = "open"
        first = self.first_open is None
        self.arm(now)
        limit = self.q["time"] if self.q.get("time") else self.s["buzz_time_limit_s"]
        if first and limit:
            self.open_deadline = now + limit

    def is_open(self):
        return self.state in ("open", "deciding")

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if not self.is_open() and self.state != "buzzed":
            return
        if pid in self.locked_out or pid in self.presses or self.stolen_from(pid) or pid in self.game.benched():
            return
        at = self.press_time(rnd, t_us, now)
        if at is None:
            return
        self.presses[pid] = at
        self.order.append(pid)
        if self.state == "buzzed":            # late arrival from before the lock: only for "next in line"
            self._make_queue()
            return
        if self.state == "open":
            self.state = "deciding"
            self.decide_at = now + self.s["decision_window_ms"] / 1000.0
        if t_us is None:
            self.rearm(now)
        if now >= self.decide_at:
            self.decide(now)

    def _make_queue(self):
        """Winner = earliest press when deciding. Once announced the winner STAYS (the user's choice): a press
        that arrives after the decision but was pressed earlier goes first in "next in line", flagged late."""
        ranked = sorted(self.presses, key=lambda p: (self.presses[p], self.order.index(p)))
        if self.winner is None or self.winner not in self.presses:
            self.winner = ranked[0]
        t0 = self.presses[self.winner]
        self.queue = []
        for p in ranked:
            if p == self.winner:
                continue
            gap = int(round((self.presses[p] - t0) * 1000))
            entry = {"player": p, "gap_ms": gap}
            if gap < 0:
                entry["late"] = True            # pressed before the winner, arrived after the decision
                entry["earlier_ms"] = -gap
            self.queue.append(entry)
        if self.game.teams_on():                 # teams: only the first press of each other team is "next"
            seen = {self.game.team_of(self.winner)}
            line = []
            for e in self.queue:
                t = self.game.team_of(e["player"])
                if t not in seen:
                    seen.add(t)
                    line.append(e)
            self.queue = line

    def decide(self, now):
        self._make_queue()
        self.state = "buzzed"
        self.decide_at = None
        self.lock()
        w = self.game.players.get(self.winner)
        if w:
            self.blink_dome([self.winner], w.color)
        self.start_countdown(now)

    def start_countdown(self, now):
        secs = self.s["steal_countdown_s"] if self.stealing else \
            (self.s["answer_countdown_s"] if self.s["answer_countdown"] else 0)
        self.countdown_total = secs or None
        self.countdown_end = now + secs if secs else None
        self.time_up = False

    def judge(self, right, now):
        if self.state != "buzzed":
            raise CommandError("nobody has buzzed in")
        pid = self.winner
        self.attempts.append({"player": pid, "right": right, **({"steal": True} if self.stealing else {})})
        if self.stealing:
            self.judge_steal(pid, right, now)
            return
        if right:
            self.game.add_points(pid, self.points(), "buzz right")
            self.finish()
            return
        if self.s["wrong_penalty"]:
            self.game.add_points(pid, -self.s["wrong_penalty"], "buzz wrong")
        self.game.lose_lives([pid])          # elimination round: a wrong answer costs a life (else nothing)
        policy = self.s["wrong_answer"]
        if policy == "steal_next":
            self.lock_out(pid)
            self.steal_tries_left = self.s["steal_tries"]
            self.stealing = True
            self.steal_from_team = self.game.team_of(pid)
            self.next_stealer(pid, now)
            return
        if policy == "end_question":
            self.finish()
            return
        if policy == "lock_out_player" or self.team_one_buzz():
            self.lock_out(pid)
        self.open(now)          # finishes by itself when nobody is left

    def judge_steal(self, pid, right, now):
        if right:
            self.game.add_points(pid, self.steal_points(), "steal right")
            self.finish()
            return
        if self.s["steal_wrong_penalty"]:
            self.game.add_points(pid, -self.s["steal_wrong_penalty"], "steal wrong")
        self.game.lose_lives([pid])
        self.lock_out(pid)
        self.steal_tries_left -= 1
        if self.steal_tries_left <= 0:
            self.finish()
            return
        self.next_stealer(pid, now)

    def next_stealer(self, wrong_pid, now):
        """Give the steal chance to the next in line; with nobody in line, open the buzzers for the others."""
        self.presses.pop(wrong_pid, None)
        if wrong_pid in self.order:
            self.order.remove(wrong_pid)
        line = [e["player"] for e in self.queue if e["player"] not in self.locked_out
                and e["player"] in self.game.players and not self.stolen_from(e["player"])]
        if not line or self.game.round_time_over():
            self.open(now)          # finishes by itself when nobody is left
            return
        self.presses = {p: t for p, t in self.presses.items() if p not in self.locked_out}
        self.order = [p for p in self.order if p in self.presses]
        self.winner = line[0]
        self._make_queue()
        self.state = "buzzed"
        w = self.game.players.get(self.winner)
        if w:
            self.blink_dome([self.winner], w.color)
        self.start_countdown(now)

    def reveal(self, now):
        self.finish()

    def finish(self):
        self.lock()
        self.state = "done"
        self.game.end_question()

    def tick(self, now):
        if self.state == "deciding" and self.decide_at is not None and now >= self.decide_at:
            self.decide(now)
            self.game.changed()
        elif self.state == "buzzed" and self.countdown_end is not None and now >= self.countdown_end:
            self.countdown_end = None
            if self.s["countdown_runs_out"] == "wrong":
                self.judge(False, now)
            else:
                self.time_up = True
            self.game.changed()
        elif self.state == "open" and self.open_deadline is not None and now >= self.open_deadline:
            self.finish()

    def shift_deadlines(self, by):
        if self.countdown_end is not None:
            self.countdown_end += by
        if self.open_deadline is not None:
            self.open_deadline += by
        if self.decide_at is not None:
            self.decide_at += by

    def snapshot(self, role, now):
        ref = self.ref_time(now)
        show_queue = role == "host" or self.s["show_next_in_line"]
        return {
            "type": "buzz", "state": self.state, "round": self.round_id,
            "open": self.is_open(),
            "winner": self.winner if self.state in ("buzzed", "done") else None,
            "queue": self.queue if (show_queue and self.state == "buzzed") else [],
            "countdown_ms": self.remaining(self.countdown_end, ref),
            "countdown_total_ms": self.countdown_total * 1000 if self.countdown_total else None,
            "time_up": self.time_up,
            "time_left_ms": self.remaining(self.open_deadline, ref),
            "locked_out": list(self.locked_out),
            "attempts": list(self.attempts),
            "skipped": self.skipped,
            "steal": ({"on": self.stealing, "tries_left": self.steal_tries_left, "points": self.steal_points()}
                      if self.steal_tries_left is not None else None),
        }

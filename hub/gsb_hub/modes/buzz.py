"""Buzz-in (first to buzz). The Pi picks the winner from the radio's press times.

States: waiting (buzzers not open yet) -> open -> deciding (short window after the first press arrives)
        -> buzzed (someone answers, countdown) -> open again (wrong + others may buzz) ... -> done
"""
from __future__ import annotations

from ..commands import CommandError
from .base import Mode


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
        self.attempts: list[dict] = []          # {"player", "right"}
        self.skipped = False

    def points(self) -> int:
        return self.q["points"] if self.q.get("points") is not None else self.s["buzz_points"]

    def points_label(self):
        return self.points()

    def eligible(self) -> list[int]:
        return [pid for pid in self.game.player_ids() if pid not in self.locked_out]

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
        if not self.eligible():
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
        if pid in self.locked_out or pid in self.presses:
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

    def decide(self, now):
        self._make_queue()
        self.state = "buzzed"
        self.decide_at = None
        self.lock()
        w = self.game.players.get(self.winner)
        if w:
            self.game.send({"cmd": "led", "to": [self.winner],
                            "leds": [{"i": "dome", "c": w.color, "fx": "blink", "ms": 250}]})
        if self.s["answer_countdown"]:
            self.countdown_end = now + self.s["answer_countdown_s"]

    def judge(self, right, now):
        if self.state != "buzzed":
            raise CommandError("nobody has buzzed in")
        pid = self.winner
        self.attempts.append({"player": pid, "right": right})
        if right:
            self.game.add_points(pid, self.points(), "buzz right")
            self.finish()
            return
        if self.s["wrong_penalty"]:
            self.game.add_points(pid, -self.s["wrong_penalty"], "buzz wrong")
        policy = self.s["wrong_answer"]
        if policy == "end_question":
            self.finish()
            return
        if policy == "lock_out_player":
            self.locked_out.append(pid)
        self.open(now)          # finishes by itself when nobody is left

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
        ref = self.pause_at if self.pause_at is not None else now
        show_queue = role == "host" or self.s["show_next_in_line"]
        return {
            "type": "buzz", "state": self.state, "round": self.round_id,
            "open": self.is_open(),
            "winner": self.winner if self.state in ("buzzed", "done") else None,
            "queue": self.queue if (show_queue and self.state == "buzzed") else [],
            "countdown_ms": self.remaining(self.countdown_end, ref),
            "countdown_total_ms": self.s["answer_countdown_s"] * 1000 if self.s["answer_countdown"] else None,
            "time_up": self.time_up,
            "time_left_ms": self.remaining(self.open_deadline, ref),
            "locked_out": list(self.locked_out),
            "attempts": list(self.attempts),
            "skipped": self.skipped,
        }

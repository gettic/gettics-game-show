"""Common parts of all modes: rounds (arm / re-arm / lock), press times, pause."""
from __future__ import annotations

from ..commands import CommandError


class Mode:
    radio_mode = "buzz"          # PROTOCOL.md arm.mode (only picks the buzzers' local feedback)
    feedback = "flash"

    def __init__(self, game, question: dict):
        self.game = game
        self.q = question
        self.s = game.settings
        self.state = "waiting"
        self.round_id = 0
        self.armed_at = 0.0              # Pi time of the latest arm
        self.round_start: dict[int, float] = {}   # round id -> Pi time it was armed (all rounds of this question)
        self.first_open = None           # Pi time the answering first opened
        self.paused_total = 0.0
        self.pause_at = None

    # --- rounds --------------------------------------------------------------
    def arm_to(self):
        return "all"

    def arm_extra(self) -> dict:
        return {}

    def arm(self, now: float) -> None:
        self.round_id = self.game.new_round_id()
        self.armed_at = now
        self.round_start[self.round_id] = now
        if self.first_open is None:
            self.first_open = now
        cmd = {"cmd": "arm", "round": self.round_id, "mode": self.radio_mode, "feedback": self.feedback,
               "to": self.arm_to()}
        cmd.update(self.arm_extra())
        self.game.send(cmd)

    def lock(self) -> None:
        if self.round_id:
            self.game.send({"cmd": "lock", "round": self.round_id, "to": "all"})

    def rearm(self, now: float) -> None:
        """Radio restarted (or sent a press without time): arm again with a NEW round number.
        Presses of the older rounds of this question stay valid (their times are kept on the Pi clock)."""
        if self.is_open():
            self.arm(now)

    def is_open(self) -> bool:
        return self.state == "open"

    def press_time(self, rnd: int, t_us, now: float) -> float | None:
        """Press time in seconds on the Pi clock (comparable across re-arms). None = press not for this question.
        t_us None (radio lost its copy times) -> arrival time, and the round is re-armed by the caller."""
        start = self.round_start.get(rnd)
        if start is None:
            return None
        if t_us is None:
            return now
        return start + t_us / 1e6

    def answer_seconds(self, at: float) -> float:
        """How long the player took, counted from the first opening, without pauses."""
        base = self.first_open if self.first_open is not None else at
        return max(0.0, at - base - self.paused_total)

    # --- pause -----------------------------------------------------------------
    def pause(self, now: float) -> None:
        self.pause_at = now
        self.lock()

    def resume(self, now: float, duration: float) -> None:
        self.pause_at = None
        self.paused_total += duration
        self.shift_deadlines(duration)
        if self.is_open():
            self.arm(now)

    def shift_deadlines(self, by: float) -> None:
        pass

    # --- defaults ----------------------------------------------------------------
    def open_buzzers(self, now: float) -> None:
        raise CommandError("this question type has no 'open buzzers' step")

    def judge(self, right: bool, now: float) -> None:
        raise CommandError("this question type is scored automatically")

    def skip(self, now: float) -> None:
        self.lock()
        self.state = "done"
        self.skipped = True
        self.game.end_question()

    def points_label(self):
        return None

    @staticmethod
    def remaining(deadline, now):
        return None if deadline is None else max(0, int(round((deadline - now) * 1000)))

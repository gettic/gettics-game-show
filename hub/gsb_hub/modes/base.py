"""Common parts of all modes: rounds (arm / re-arm / lock), press times, pause."""
from __future__ import annotations

import math

from ..commands import CommandError


def half_up(x: float) -> int:
    """Round .5 up, like JavaScript's Math.round in the editor preview (Python's round() goes to even)."""
    return int(math.floor(x + 0.5))


def round10(x: float) -> int:
    """Points are shown in steps of 10."""
    return half_up(x / 10.0) * 10


def scaled_min(q, s, max_key: str, min_key: str) -> int:
    """The lowest points of a sliding scale: the setting, or (the question has its own points) the same share of
    those points."""
    if q.get("points") is not None and s[max_key]:
        return half_up(q["points"] * s[min_key] / s[max_key])
    return s[min_key]


class Mode:
    radio_mode = "buzz"          # PROTOCOL.md arm.mode (only picks the buzzers' local feedback)
    feedback = "flash"

    def __init__(self, game, question: dict):
        self.game = game
        self.q = question
        self.s = game.active_settings()   # the quiz settings with the round's own rules on top
        self.state = "waiting"
        self.round_id = 0
        self.armed_at = 0.0              # Pi time of the latest arm
        self.round_start: dict[int, float] = {}   # round id -> Pi time it was armed (all rounds of this question)
        self.first_open = None           # Pi time the answering first opened
        self.paused_total = 0.0
        self.pause_at = None

    # --- rounds --------------------------------------------------------------
    def arm_to(self):
        out = self.game.benched()        # elimination: players who are out and watch are not armed
        return "all" if not out else [p for p in self.game.player_ids() if p not in out]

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
        self.game.team_lights()          # an arm hands the glow band back to the dome: team colors again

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
    def ref_time(self, now: float) -> float:
        """The time the clocks on screen show: the moment of the pause while paused."""
        return self.pause_at if self.pause_at is not None else now

    def blink_dome(self, to: list, color: str) -> None:
        """The answering buzzer's dome blinks in its color."""
        self.game.send({"cmd": "led", "to": to, "leds": [{"i": "dome", "c": color, "fx": "blink", "ms": 250}]})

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
        raise CommandError("Buzzers open by themselves for this question.")

    def judge(self, right: bool, now: float) -> None:
        raise CommandError("This question scores itself.")

    def skip(self, now: float) -> None:
        self.lock()
        self.state = "done"
        self.skipped = True
        self.game.end_question()

    def next_step(self, now: float) -> None:
        """The one-button "next" during a question: the reveal (a final wager shows the question first)."""
        self.reveal(now)

    def next_label(self) -> str:
        return "Reveal the answer"

    def hides_question(self) -> bool:
        """True while the show may not see the question yet (final wager: the players are betting)."""
        return False

    def category(self):
        return None

    def round_time_up(self, now: float) -> None:
        """Speed round: the round clock ran out. The question ends now with what was answered; a player who
        already buzzed in may still answer (the host judges, then the round ends)."""
        if self.state in ("buzzed", "deciding", "done"):
            return
        self.reveal(now)

    def points_label(self):
        return None

    def options(self):
        """The answer texts shown for A-D (a mode may make them, e.g. number ranges)."""
        return self.q.get("options")

    def answer_info(self) -> dict:
        """Extra answer fields for the host and, after the reveal, the show (e.g. the right letter a mode works out)."""
        return {}

    @staticmethod
    def remaining(deadline, now):
        return None if deadline is None else max(0, int(round((deadline - now) * 1000)))

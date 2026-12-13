"""Picture reveal: a buzz-in question whose picture starts blurry and gets sharper step by step.

The reveal clock runs only while the buzzers are open (not while someone answers, not while paused). Every
reveal_step_s seconds the picture gets one step sharper, up to reveal_steps. A right answer scores the points of
the step the winner buzzed at: reveal_points_max at step 1 down to reveal_points_min at the last step.
After a wrong answer the clock goes on (reveal_keeps_going) or the picture stays as it is.
Everything else (queue, steal, countdown, lock-out) is buzz mode. The show draws the steps itself
(show.js: a small canvas scaled up, cheap on a Pi 3); the hub only says which step it is.
"""
from __future__ import annotations

from .base import round10, scaled_min
from .buzz import BuzzMode


class PictureRevealMode(BuzzMode):
    def __init__(self, game, question):
        super().__init__(game, question)
        self.clock_acc = 0.0          # seconds the picture has been getting sharper
        self.clock_since = None       # Pi time the clock last started (None = stopped)
        self.buzz_step = None         # the step the current answerer buzzed at
        self.shown_step = 1
        self.had_wrong = False

    # --- the reveal clock ---------------------------------------------------------
    def steps(self) -> int:
        return self.s["reveal_steps"]

    def elapsed(self, now) -> float:
        return self.clock_acc + (max(0.0, now - self.clock_since) if self.clock_since is not None else 0.0)

    def step_at(self, elapsed: float) -> int:
        return max(1, min(self.steps(), 1 + int(elapsed // self.s["reveal_step_s"])))

    def stop_clock(self, at):
        if self.clock_since is not None:
            self.clock_acc += max(0.0, at - self.clock_since)
            self.clock_since = None

    def max_points(self) -> int:
        return self.q["points"] if self.q.get("points") is not None else self.s["reveal_points_max"]

    def min_points(self) -> int:
        return scaled_min(self.q, self.s, "reveal_points_max", "reveal_points_min")

    def points_at(self, step: int) -> int:
        hi, lo = self.max_points(), self.min_points()
        frac = (step - 1) / max(1, self.steps() - 1)
        return round10(hi - (hi - lo) * frac)

    def current_step(self, now) -> int:
        if self.buzz_step is not None and self.state in ("buzzed", "done"):
            return self.buzz_step
        return self.step_at(self.elapsed(now))

    def points(self) -> int:
        """What a right answer is worth now (the step the answerer buzzed at)."""
        return self.points_at(self.current_step(self.game.now()))

    # --- flow (buzz mode plus the clock) -----------------------------------------------
    def open(self, now):
        super().open(now)
        if self.state == "open":
            self.buzz_step = None
            if not self.had_wrong or self.s["reveal_keeps_going"]:
                self.clock_since = now

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if self.state == "open" and pid not in self.locked_out and pid not in self.presses:
            at = self.press_time(rnd, t_us, now)
            if at is not None:
                self.stop_clock(min(now, at))                 # the picture freezes at the first buzz
        super().on_press(pid, btn, t_us, press_no, rnd, now)

    def decide(self, now):
        self.stop_clock(now)
        self.buzz_step = self.step_at(self.clock_acc)
        super().decide(now)

    def judge(self, right, now):
        if self.state == "buzzed" and not right:
            self.had_wrong = True
        super().judge(right, now)

    def shift_deadlines(self, by):
        super().shift_deadlines(by)
        if self.clock_since is not None:
            self.clock_since += by

    def tick(self, now):
        super().tick(now)
        if self.state in ("open", "deciding", "waiting"):
            step = self.step_at(self.elapsed(now))
            if step != self.shown_step:
                self.shown_step = step
                self.game.changed()

    def snapshot(self, role, now):
        ref = self.ref_time(now)
        d = super().snapshot(role, now)
        d["type"] = "picture_reveal"
        step = self.current_step(ref)
        d["reveal"] = {"step": step, "steps": self.steps(), "step_s": self.s["reveal_step_s"],
                       "style": self.s["reveal_style"], "running": self.clock_since is not None,
                       "points_now": self.points_at(step), "points_max": self.max_points(),
                       "points_min": self.min_points()}
        return d

"""Multiple choice A-D and true/false (two side buttons). Scored by the Pi at the reveal.

States: open (timer runs) -> closed (time up / everyone answered) -> done (revealed and scored)
"""
from __future__ import annotations

from .base import Mode

LETTERS = ("A", "B", "C", "D")


class ChoiceMode(Mode):
    radio_mode = "choice"
    feedback = "hold"

    def __init__(self, game, question):
        super().__init__(game, question)
        self.answers: dict[int, dict] = {}     # player -> {"btn", "at", "press_no"}
        self.deadline = None
        self.results: dict[int, dict] = {}
        self.split = None
        self.skipped = False

    # --- question shape (overridden by true/false) -----------------------------
    def buttons(self) -> list[str]:
        return list(LETTERS[:len(self.q.get("options") or [])])

    def correct_button(self) -> str:
        return self.q["correct"]

    def time_s(self) -> int:
        return self.q["time"] if self.q.get("time") else self.s["choice_time_s"]

    def arm_extra(self):
        cols = self.game.answer_colors
        return {"leds": [{"i": b, "c": cols[b], "fx": "solid"} for b in self.buttons()]}

    def points_label(self):
        if self.s["choice_points"] == "fixed":
            return self.q["points"] if self.q.get("points") is not None else self.s["choice_fixed_points"]
        return self.max_points()

    def max_points(self):
        return self.q["points"] if self.q.get("points") is not None else self.s["choice_points_max"]

    def min_points(self):
        if self.q.get("points") is not None and self.s["choice_points_max"]:
            return int(round(self.q["points"] * self.s["choice_points_min"] / self.s["choice_points_max"]))
        return self.s["choice_points_min"]

    # --- flow ------------------------------------------------------------------
    def start(self, now):
        self.state = "open"
        self.arm(now)
        self.deadline = now + self.time_s()

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if self.state != "open" or btn not in self.buttons():
            return
        at = self.press_time(rnd, t_us, now)
        if at is None:
            return
        old = self.answers.get(pid)
        if old is not None:
            # locked: the earliest press counts (a replayed earlier press may still arrive later);
            # changeable: the latest press before the time is up counts.
            if self.s["choice_answer_change"] == "locked":
                if at >= old["at"]:
                    return
            elif at <= old["at"]:
                return
        self.answers[pid] = {"btn": btn, "at": at, "press_no": press_no, "round": rnd}
        if t_us is None:
            self.rearm(now)
        if self.s["end_when_all_answered"]:
            wanted = set(self.game.connected_player_ids())
            if wanted and wanted <= set(self.answers):
                self.close(now)

    def close(self, now):
        if self.state != "open":
            return
        self.state = "closed"
        self.lock()
        self.game.changed()
        if self.s["choice_reveal"] == "auto":
            self.reveal(now)

    def tick(self, now):
        if self.state == "open" and self.deadline is not None and now >= self.deadline:
            self.close(now)

    def shift_deadlines(self, by):
        if self.deadline is not None:
            self.deadline += by

    def score_for(self, seconds: float) -> int:
        if self.s["choice_points"] == "fixed":
            return self.points_label()
        hi, lo = self.max_points(), self.min_points()
        frac = min(1.0, max(0.0, seconds / max(0.001, self.time_s())))
        return int(round((hi - (hi - lo) * frac) / 10.0)) * 10

    def reveal(self, now):
        if self.state == "open":
            self.close(now)
        if self.state != "closed":
            return
        correct = self.correct_button()
        self.split = {b: 0 for b in self.buttons()}
        for pid, a in self.answers.items():
            if pid not in self.game.players:
                continue
            self.split[a["btn"]] = self.split.get(a["btn"], 0) + 1
            secs = self.answer_seconds(a["at"])
            right = a["btn"] == correct
            pts = self.score_for(secs) if right else -self.s["choice_wrong_penalty"]
            self.results[pid] = {"btn": a["btn"], "right": right, "points": pts, "ms": int(round(secs * 1000))}
            if pts:
                self.game.add_points(pid, pts, "choice right" if right else "choice wrong")
        self.game.send({"cmd": "reveal", "round": self.round_id, "right": self.game.reveal_colors["right"], "wrong": self.game.reveal_colors["wrong"],
                        "correct": correct, "picks": {str(p): a["btn"] for p, a in self.answers.items()}})
        self.state = "done"
        self.game.end_question()

    def snapshot(self, role, now):
        ref = self.pause_at if self.pause_at is not None else now
        done = self.state == "done"
        d = {
            "type": self.q["type"], "state": self.state, "round": self.round_id,
            "open": self.state == "open", "buttons": self.buttons(),
            "answered": sorted(self.answers), "answered_count": len(self.answers),
            "players_total": len(self.game.players),
            "time_left_ms": self.remaining(self.deadline, ref) if self.state == "open" else 0,
            "time_total_ms": self.time_s() * 1000,
            "skipped": self.skipped,
        }
        if done:
            d["results"] = {str(k): v for k, v in self.results.items()}
            if self.s["show_answer_split"] or role == "host":
                d["split"] = self.split
        elif role == "host":
            d["picks"] = {str(k): v["btn"] for k, v in self.answers.items()}
        return d


class TrueFalseMode(ChoiceMode):
    radio_mode = "truefalse"

    def buttons(self):
        return [self.s["true_button"], self.s["false_button"]]

    def correct_button(self):
        return self.s["true_button"] if self.q["correct"] else self.s["false_button"]

    def time_s(self):
        return self.q["time"] if self.q.get("time") else self.s["truefalse_time_s"]

    def snapshot(self, role, now):
        d = super().snapshot(role, now)
        d["true_button"], d["false_button"] = self.s["true_button"], self.s["false_button"]
        return d

"""Closest number: a numeric question, A-D are ranges. The right range scores in full, a range next to it
scores number_near_points_pct % of that. Otherwise it plays exactly like multiple choice (same timer, arming,
locked / changeable answers, reveal).
"""
from __future__ import annotations

from .. import numranges
from .base import round10
from .choice import LETTERS, ChoiceMode


class NumberMode(ChoiceMode):
    log_name = "number"

    def __init__(self, game, question):
        super().__init__(game, question)
        given = question.get("ranges")
        self.ranges = given if given else numranges.make(question["answer"], 4, question.get("id", ""))

    def buttons(self):
        return list(LETTERS[:len(self.ranges)])

    def options(self):
        return [numranges.label(r) for r in self.ranges]

    def correct_button(self):
        i = numranges.index_of(self.ranges, self.q["answer"])
        return LETTERS[i] if i is not None else None

    def near_buttons(self) -> list[str]:
        if not self.s["number_near_points_pct"]:
            return []
        i = numranges.index_of(self.ranges, self.q["answer"])
        if i is None:
            return []
        return [LETTERS[j] for j in (i - 1, i + 1) if 0 <= j < len(self.ranges)]

    def points_kind(self):
        return self.s["number_points"]

    def judge_pick(self, btn, seconds):
        if btn == self.correct_button():
            return {"right": True, "points": self.score_for(seconds)}
        if btn in self.near_buttons():
            pts = self.score_for(seconds) * self.s["number_near_points_pct"] / 100.0
            return {"right": False, "near": True, "points": round10(pts)}
        return {"right": False, "points": -self.s["choice_wrong_penalty"]}

    def answer_info(self):
        return {"correct": self.correct_button(), "answer": numranges.fmt(self.q["answer"]), "near": self.near_buttons()}

    def snapshot(self, role, now):
        d = super().snapshot(role, now)
        d["near_pct"] = self.s["number_near_points_pct"]
        if self.state == "done":
            d["near"] = self.near_buttons()
        return d

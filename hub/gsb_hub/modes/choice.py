"""Multiple choice A-D and true/false (two side buttons). Scored by the Pi at the reveal.

States: open (timer runs) -> closed (time up / everyone answered) -> done (revealed and scored)
"""
from __future__ import annotations

from ..quiz import LETTERS
from .base import Mode, round10, scaled_min


class ChoiceMode(Mode):
    radio_mode = "choice"
    feedback = "hold"
    log_name = "choice"                     # score log reason prefix

    def __init__(self, game, question):
        super().__init__(game, question)
        self.answers: dict[int, dict] = {}     # player -> {"btn", "at", "press_no"}
        self.deadline = None
        self.results: dict[int, dict] = {}
        self.split = None
        self.skipped = False
        self.team_results = None                # teams: team index -> points for this question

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

    def points_kind(self) -> str:
        return self.s["choice_points"]

    def points_label(self):
        if self.points_kind() == "fixed":
            return self.q["points"] if self.q.get("points") is not None else self.s["choice_fixed_points"]
        return self.max_points()

    def max_points(self):
        return self.q["points"] if self.q.get("points") is not None else self.s["choice_points_max"]

    def min_points(self):
        return scaled_min(self.q, self.s, "choice_points_max", "choice_points_min")

    # --- flow ------------------------------------------------------------------
    def start(self, now):
        self.state = "open"
        self.arm(now)
        self.deadline = now + self.time_s()

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if self.state != "open" or btn not in self.buttons() or pid in self.game.benched():
            return
        at = self.press_time(rnd, t_us, now)
        if at is None:
            return
        if not self._counts(self.answers.get(pid), at):
            return
        self.answers[pid] = {"btn": btn, "at": at, "press_no": press_no, "round": rnd}
        if t_us is None:
            self.rearm(now)
        if self.s["end_when_all_answered"]:
            wanted = set(self.game.connected_player_ids()) - self.game.benched()
            if wanted and wanted <= set(self.answers):
                self.close(now)

    def _counts(self, old, at) -> bool:
        """Does a new press replace an earlier one? Locked: the earliest counts (a replayed earlier press may still
        arrive later); changeable: the latest press before the time is up counts."""
        if old is None:
            return True
        return at < old["at"] if self.s["choice_answer_change"] == "locked" else at > old["at"]

    def life_losers(self) -> list[int]:
        """Elimination: who loses a life after the reveal (a wrong answer; with lose_life_on = wrong_or_no_answer
        also no answer from a buzzer that is connected)."""
        no_answer = self.s["lose_life_on"] == "wrong_or_no_answer"
        conn = set(self.game.connected_player_ids())
        out = []
        for pid in self.game.player_ids():
            r = self.results.get(pid)
            if (r is not None and not r["right"]) or (r is None and no_answer and pid in conn):
                out.append(pid)
        return out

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
        if self.points_kind() == "fixed":
            return self.points_label()
        hi, lo = self.max_points(), self.min_points()
        frac = min(1.0, max(0.0, seconds / max(0.001, self.time_s())))
        return round10(hi - (hi - lo) * frac)

    def judge_pick(self, btn: str, seconds: float) -> dict:
        """One player's result: {"right", "points"} (+ more fields a mode adds)."""
        right = btn == self.correct_button()
        return {"right": right, "points": self.score_for(seconds) if right else -self.s["choice_wrong_penalty"]}

    def reveal(self, now):
        if self.state == "open":
            self.close(now)
        if self.state != "closed":
            return
        self.count_split()
        team_way = self.s["team_choice_score"] if self.game.teams_on() else None
        for pid, a in self.answers.items():
            if pid not in self.game.players:
                continue
            secs = self.answer_seconds(a["at"])
            res = self.judge_pick(a["btn"], secs)
            pts = res["points"]
            self.results[pid] = {"btn": a["btn"], **res, "ms": int(round(secs * 1000))}
            if pts and team_way in (None, "sum"):
                reason = "right" if res["right"] else "near" if res.get("near") else "wrong"
                self.game.add_points(pid, pts, f"{self.log_name} {reason}")
        if team_way:
            self.score_teams(team_way)
        self.finish_reveal()

    def count_split(self) -> None:
        """How many players picked each answer (shown after the reveal)."""
        self.split = {b: 0 for b in self.buttons()}
        for pid, a in self.answers.items():
            if pid in self.game.players:
                self.split[a["btn"]] = self.split.get(a["btn"], 0) + 1

    def finish_reveal(self) -> None:
        """The end of every A-D reveal: the buzzers show right / wrong, lives are lost (elimination), done."""
        self.game.send({"cmd": "reveal", "round": self.round_id, "right": self.game.reveal_colors["right"],
                        "wrong": self.game.reveal_colors["wrong"], "correct": self.correct_button(),
                        "picks": {str(p): a["btn"] for p, a in self.answers.items()}})
        if self.game.in_elimination():
            self.game.lose_lives(self.life_losers())
        self.state = "done"
        self.game.end_question()

    def score_teams(self, way: str) -> None:
        """Teams: what each team got for this question. "sum": the members' points (already on the players);
        "average" / "best": the team gets the average / the best of its members (no answer = 0 points) as team
        points, and the players' own scores stay as they are."""
        self.team_results = {}
        for t in self.game.teams():
            members = [pid for pid in self.game.team_members(t["index"])
                       if pid in self.answers or self.game.buzzers.get(pid) is None or self.game.buzzers[pid].connected]
            pts = [self.results.get(pid, {}).get("points", 0) for pid in members]
            if not pts:
                got = 0
            elif way == "sum":
                got = sum(pts)
            elif way == "best":
                got = max(pts)
            else:
                got = round10(sum(pts) / len(pts))
            self.team_results[t["index"]] = got
            if way != "sum":
                self.game.add_team_points(t["index"], got, f"{self.log_name} team {way}")

    def snapshot(self, role, now):
        ref = self.ref_time(now)
        done = self.state == "done"
        d = {
            "type": self.q["type"], "state": self.state, "round": self.round_id,
            "open": self.state == "open", "buttons": self.buttons(),
            "answered": sorted(self.answers), "answered_count": len(self.answers),
            "players_total": len(self.game.players) - len(self.game.benched() - set(self.answers)),
            "time_left_ms": self.remaining(self.deadline, ref) if self.state == "open" else 0,
            "time_total_ms": self.time_s() * 1000,
            "skipped": self.skipped,
        }
        if done:
            d["results"] = {str(k): v for k, v in self.results.items()}
            if self.team_results is not None:
                d["team_results"] = {str(k): v for k, v in self.team_results.items()}
                d["team_score_way"] = self.s["team_choice_score"]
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

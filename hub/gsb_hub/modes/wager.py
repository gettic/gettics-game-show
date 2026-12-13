"""Final wager: the A-D questions (multiple choice, true/false, closest number) of a round of kind "wager".

First the category shows and everyone bets part of their points with A-D (wager_steps, e.g. 10 / 25 / 50 / 100 %).
The bets stay secret on the show until the reveal; the host sees them. Then the question plays as usual (same
timer and arming as multiple choice). Right = + the bet, wrong or no answer = - the bet.
Teams with wager_teams = "team": one bet and one answer per team (the first press of any member counts, or the
last one when answers can be changed), and the team's points are what is bet (as team points).

States: betting (bet timer) -> bets_closed (waits for the host) -> open -> closed -> done
The mixin goes in front of the question's own mode class (see make_mode), so scoring is the only thing it replaces.
"""
from __future__ import annotations

from .. import settings as settings_mod
from ..commands import CommandError
from .base import half_up
from .choice import LETTERS

BETTING = ("betting", "bets_closed")


class WagerMixin:
    log_name = "wager"

    def __init__(self, game, question):
        super().__init__(game, question)
        self.steps = settings_mod.wager_steps(self.s)
        self.bets: dict = {}          # key (player id, or team index) -> {"btn", "at", "by"}
        self.stakes: dict | None = None   # key -> {"btn", "pct", "points"} once the bets are closed
        self.bet_rounds: set = set()  # radio rounds armed for betting (their presses are bets, not answers)
        self.answer_radio_mode = self.radio_mode
        self.radio_mode = "choice"    # betting always uses all of A-D (also for a true/false question)

    # --- who bets ----------------------------------------------------------------------
    def by_team(self) -> bool:
        return self.game.teams_on() and self.s["wager_teams"] == "team"

    def key_of(self, pid):
        return self.game.team_of(pid) if self.by_team() else pid

    def betters(self) -> list:
        if self.by_team():
            return [t["index"] for t in self.game.teams() if self.game.team_members(t["index"])]
        return self.game.player_ids()

    def connected_keys(self) -> set:
        conn = set(self.game.connected_player_ids())
        if self.by_team():
            return {t for t in self.betters() if any(p in conn for p in self.game.team_members(t))}
        return {p for p in self.betters() if p in conn}

    def score_of(self, key) -> int:
        if self.by_team():
            return self.game.team_score(key)
        p = self.game.players.get(key)
        return p.score if p else 0

    def stake_for(self, key, btn) -> dict:
        pct = self.steps[LETTERS.index(btn)] if btn in LETTERS[:len(self.steps)] else 0
        base = max(0, self.score_of(key), self.s["wager_min_points"])
        return {"btn": btn, "pct": pct, "points": half_up(base * pct / 100.0)}

    # --- question shape ---------------------------------------------------------------------
    def buttons(self):
        if self.state in BETTING:
            return list(LETTERS[:len(self.steps)])
        return super().buttons()

    def points_label(self):
        return None                   # the points are the bets

    def hides_question(self):
        return self.state in BETTING

    def category(self):
        c = " ".join(str(self.q.get("category") or "").split())
        if c:
            return c
        q = self.game.quiz
        return q["rounds"][self.game.pos[0]]["title"] if q and self.game.pos else ""

    def is_open(self):
        return self.state in ("open", "betting")

    def arm(self, now):
        super().arm(now)
        if self.state == "betting":
            self.bet_rounds.add(self.round_id)

    # --- flow ----------------------------------------------------------------------------
    def start(self, now):
        self.state = "betting"
        self.arm(now)
        self.deadline = now + self.s["wager_bet_time_s"]

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if self.state == "betting":
            self.bet_press(pid, btn, t_us, rnd, now)
        elif self.state == "open" and rnd not in self.bet_rounds:
            if self.by_team():
                self.team_answer(pid, btn, t_us, press_no, rnd, now)
            else:
                super().on_press(pid, btn, t_us, press_no, rnd, now)

    def bet_press(self, pid, btn, t_us, rnd, now):
        if rnd not in self.bet_rounds or btn not in self.buttons():
            return
        at = self.press_time(rnd, t_us, now)
        key = self.key_of(pid)
        if at is None or key is None or not self._counts(self.bets.get(key), at):
            return
        self.bets[key] = {"btn": btn, "at": at, "by": pid}
        if t_us is None:
            self.rearm(now)
        if self.s["end_when_all_answered"]:
            wanted = self.connected_keys()
            if wanted and wanted <= set(self.bets):
                self.close_bets(now)

    def team_answer(self, pid, btn, t_us, press_no, rnd, now):
        """Teams answer together: one answer per team, kept under the member who pressed it."""
        t = self.game.team_of(pid)
        if t is None or btn not in self.buttons():
            return
        at = self.press_time(rnd, t_us, now)
        if at is None:
            return
        old_pid = next((p for p in self.answers if self.game.team_of(p) == t), None)
        if not self._counts(self.answers.get(old_pid), at):
            return
        self.answers.pop(old_pid, None)
        self.answers[pid] = {"btn": btn, "at": at, "press_no": press_no, "round": rnd}
        if t_us is None:
            self.rearm(now)
        if self.s["end_when_all_answered"]:
            wanted = self.connected_keys()
            if wanted and wanted <= {self.game.team_of(p) for p in self.answers}:
                self.close(now)

    def close_bets(self, now):
        if self.state != "betting":
            return
        self.lock()
        self.state = "bets_closed"
        smallest = LETTERS[self.steps.index(min(self.steps))]
        self.stakes = {}
        for key in self.betters():
            b = self.bets.get(key)
            btn = b["btn"] if b else (smallest if self.s["wager_no_bet"] == "smallest" else None)
            self.stakes[key] = {**self.stake_for(key, btn), "auto": b is None and btn is not None}
        self.game.changed()

    def show_question(self, now):
        if self.state == "betting":
            self.close_bets(now)
        if self.state != "bets_closed":
            raise CommandError("The question is already on screen.")
        self.state = "open"
        self.radio_mode = self.answer_radio_mode
        self.first_open = None            # answer times count from the question, not from the bets
        self.arm(now)
        self.deadline = now + self.time_s()
        self.game.changed()

    def open_buzzers(self, now):
        if self.state in BETTING:
            self.show_question(now)
        else:
            super().open_buzzers(now)

    def next_step(self, now):
        if self.state in BETTING:
            self.show_question(now)
        else:
            self.reveal(now)

    def next_label(self):
        return "Show the question" if self.state in BETTING else "Reveal the answer"

    def tick(self, now):
        if self.state == "betting":
            if self.deadline is not None and now >= self.deadline:
                self.close_bets(now)
            return
        super().tick(now)

    # --- scoring -------------------------------------------------------------------------
    def reveal(self, now):
        if self.state in BETTING:
            raise CommandError("Show the question first: the players are still betting.")
        if self.state == "open":
            self.close(now)
        if self.state != "closed":
            return
        correct = self.correct_button()
        self.count_split()
        team = self.by_team()
        self.team_results = {} if team else None
        for key, stake in (self.stakes or {}).items():
            if team:
                pid = next((p for p in self.answers if self.game.team_of(p) == key), None)
            else:
                if key not in self.game.players:
                    continue
                pid = key if key in self.answers else None
            a = self.answers.get(pid) if pid is not None else None
            right = a is not None and a["btn"] == correct
            delta = stake["points"] if right else -stake["points"]
            have = self.score_of(key)
            if not self.s["wager_negative_scores"]:
                delta = max(have + delta, min(have, 0)) - have      # not below 0 (or below where it already was)
            reason = "wager right" if right else "wager wrong"
            res = {"btn": a["btn"] if a else None, "right": right, "bet": stake["points"], "pct": stake["pct"]}
            if team:
                self.game.add_team_points(key, delta, reason)
                self.team_results[key] = delta
                if pid is not None:
                    self.results[pid] = {**res, "points": 0, "team": key}
            else:
                self.game.add_points(key, delta, reason)
                self.results[key] = {**res, "points": delta}
        for pid, a in self.answers.items():          # joined after the bets: answered, nothing at stake
            if pid not in self.results and pid in self.game.players:
                self.results[pid] = {"btn": a["btn"], "right": a["btn"] == correct, "points": 0, "bet": 0, "pct": 0}
        self.finish_reveal()

    def snapshot(self, role, now):
        d = super().snapshot(role, now)
        ref = self.ref_time(now)
        betting = self.state in BETTING
        w = {"phase": self.state if betting else ("done" if self.state == "done" else "question"),
             "steps": list(self.steps), "by_team": self.by_team(), "category": self.category(),
             "bet_count": len(self.bets), "bet_total": len(self.betters()), "betted": sorted(self.bets),
             "no_bet": self.s["wager_no_bet"]}
        if betting:
            d.update(open=self.state == "betting", answered=[], answered_count=0, skipped=False,
                     time_left_ms=self.remaining(self.deadline, ref) if self.state == "betting" else 0,
                     time_total_ms=self.s["wager_bet_time_s"] * 1000)
        elif self.by_team():
            d["answered_count"] = len({self.game.team_of(p) for p in self.answers})
            d["players_total"] = len(self.betters())
        if role == "host" or self.state == "done":
            if self.stakes is not None:
                w["stakes"] = {str(k): v for k, v in self.stakes.items()}
            elif role == "host":                    # betting: what each bet is worth right now
                w["stakes"] = {str(k): self.stake_for(k, b["btn"]) for k, b in self.bets.items()}
        if self.team_results is not None and self.state == "done":
            d["team_score_way"] = "wager"
        d["wager"] = w
        return d

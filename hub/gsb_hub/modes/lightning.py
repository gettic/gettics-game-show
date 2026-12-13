"""Lightning bonus: one player (or, in teams, one team) plays the questions of a round of kind "lightning" alone.

The first question waits in an "intro" state: the show presents who plays and the pot, the host may pick another
player (lightning_pick) and starts the bonus. Then the questions follow each other quickly (lightning_time_s each,
the next one by itself after lightning_auto_next_s). The first right answer puts lightning_start_pot in the pot and
every right answer after it doubles it; a wrong answer (or no answer) ends the bonus (the pot is lost or kept,
lightning_wrong). The engine keeps the pot (Game.lightning); the modes only report right or wrong.

A-D questions (multiple choice, true/false, closest number: only the right range counts) arm only the bonus
player's buzzer(s); the first press counts. A buzz-in question needs no buzzing: the player answers out loud at
once (the answer countdown runs) and the host judges.
The mixins go in front of the question's own mode class (see make_mode).
"""
from __future__ import annotations

from ..commands import CommandError


class LightningMixin:
    log_name = "lightning"

    def players_in(self) -> list[int]:
        return self.game.lightning_players()

    def arm_to(self):
        return self.players_in()

    def points_label(self):
        return None                      # the pot counts, not the question's points

    def hides_question(self):
        return self.state == "intro"     # the show presents the player first

    def start(self, now):
        if not self.game.lightning["started"]:
            self.state = "intro"
            return
        self.go(now)

    def begin(self, now):
        if self.state != "intro":
            raise CommandError("The bonus has already started.")
        if not self.players_in():
            raise CommandError("Pick who plays first.")
        self.game.lightning["started"] = True
        self.go(now)
        self.game.changed()

    def open_buzzers(self, now):
        if self.state == "intro":
            self.begin(now)
        else:
            super().open_buzzers(now)

    def next_step(self, now):
        if self.state == "intro":
            self.begin(now)
        else:
            self.reveal(now)

    def next_label(self):
        return "Start the bonus" if self.state == "intro" else super().next_label()

    def round_time_up(self, now):
        pass


class LightningChoiceMixin(LightningMixin):
    def go(self, now):
        super(LightningMixin, self).start(now)       # the question type's own start: open, arm, timer

    def on_press(self, pid, btn, t_us, press_no, rnd, now):
        if self.state != "open" or pid not in self.players_in() or btn not in self.buttons():
            return
        at = self.press_time(rnd, t_us, now)
        if at is None:
            return
        old = next(iter(self.answers.values()), None)
        if old is not None and at >= old["at"]:
            return                                   # one answer: the first press counts (also across a team)
        self.answers = {pid: {"btn": btn, "at": at, "press_no": press_no, "round": rnd}}
        self.close(now)

    def reveal(self, now):
        if self.state == "intro":
            raise CommandError("Start the bonus first.")
        if self.state == "open":
            self.close(now)
        if self.state != "closed":
            return
        correct = self.correct_button()
        self.count_split()
        right = False
        for pid, a in self.answers.items():
            right = a["btn"] == correct
            self.results[pid] = {"btn": a["btn"], "right": right, "points": 0,
                                 "ms": int(round(self.answer_seconds(a["at"]) * 1000))}
        self.game.lightning_answer(right)
        self.finish_reveal()

    def snapshot(self, role, now):
        d = super().snapshot(role, now)
        d.update(players_total=1, answered_count=min(1, len(self.answers)))
        return d


class LightningBuzzMixin(LightningMixin):
    def go(self, now):
        who = self.players_in()
        self.winner = who[0]
        self.first_open = now
        self.state = "buzzed"
        t = self.game.lightning["team"]
        color = self.game.teams()[t]["color"] if t is not None else self.game.players[self.winner].color
        self.blink_dome(who, color)
        self.start_countdown(now)

    def judge(self, right, now):
        if self.state != "buzzed":
            raise CommandError("Start the bonus first." if self.state == "intro" else "This question is over.")
        self.attempts.append({"player": self.winner, "right": right})
        self.game.lightning_answer(right)
        self.finish()

    def reveal(self, now):
        if self.state == "intro":
            raise CommandError("Start the bonus first.")
        if self.state == "buzzed":
            raise CommandError("Judge the answer first: Right or Wrong (or skip the question).")

    def next_label(self):
        return "Start the bonus" if self.state == "intro" else "Judge: Right or Wrong"

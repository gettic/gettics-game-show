"""Per-quiz settings: ONE table holds every game rule with its default.

Every rule is a setting (never hard-coded). The editor builds its settings page from SETTINGS,
and resolve() validates a quiz's settings and fills in defaults.
Adding a rule = one Setting(...) line here + the code that reads it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

BUTTONS = ("A", "B", "C", "D")


@dataclass(frozen=True)
class Setting:
    key: str
    kind: str                 # "choice" | "int" | "bool" | "text"
    default: Any
    label: str
    group: str = "General"
    choices: tuple = ()       # for "choice": (value, label) pairs
    min: int | None = None
    max: int | None = None
    help: str = ""
    advanced: bool = False
    quiz_only: bool = False   # True = one value for the whole quiz (a round can't change it)
    round_only: bool = False  # True = set per round only (the kind of round and its own rules)

    def describe(self) -> dict:
        d = {"key": self.key, "kind": self.kind, "default": self.default, "label": self.label,
             "group": self.group, "help": self.help, "advanced": self.advanced, "quiz_only": self.quiz_only,
             "round_only": self.round_only}
        if self.choices:
            d["choices"] = [{"value": v, "label": l} for v, l in self.choices]
        if self.min is not None:
            d["min"] = self.min
        if self.max is not None:
            d["max"] = self.max
        return d


SETTINGS: tuple[Setting, ...] = (
    # --- Buzz-in (first to buzz) ---
    Setting("buzz_points", "int", 1000, "Points for a right buzz-in answer", "Buzz-in", min=0, max=100000),
    Setting("wrong_answer", "choice", "lock_out_player", "After a wrong answer", "Buzz-in",
            choices=(("lock_out_player", "Others can buzz; the wrong player sits out"),
                     ("reopen_all", "Everyone can buzz again"),
                     ("end_question", "Question over"),
                     ("steal_next", "The next in line may steal"))),
    Setting("wrong_penalty", "int", 0, "Minus points for a wrong answer (0 = no penalty)", "Buzz-in",
            min=0, max=100000),
    Setting("answer_countdown", "bool", True, "Answer countdown after a buzz", "Buzz-in"),
    Setting("answer_countdown_s", "int", 5, "Countdown length (seconds)", "Buzz-in", min=1, max=60),
    Setting("countdown_runs_out", "choice", "wrong", "When the countdown runs out", "Buzz-in",
            choices=(("wrong", "Counts as a wrong answer"), ("host", "Host decides"))),
    Setting("buzz_opens", "choice", "on_show", "Buzzers open", "Buzz-in",
            choices=(("on_show", "As soon as the question shows"), ("host", "When the host opens them"))),
    Setting("buzz_time_limit_s", "int", 0, "Time to buzz before the question ends (0 = no limit)", "Buzz-in",
            min=0, max=600),
    Setting("steal_points_pct", "int", 50, "Steal: points (% of the question's points)", "Buzz-in",
            min=0, max=100, help="Only with \"The next in line may steal\". With nobody in line, the first to buzz may steal."),
    Setting("steal_tries", "int", 1, "Steal: how many players may try", "Buzz-in", min=1, max=9),
    Setting("steal_countdown_s", "int", 5, "Steal: answer countdown (seconds, 0 = none)", "Buzz-in",
            min=0, max=60),
    Setting("steal_wrong_penalty", "int", 0, "Steal: minus points for a wrong answer (0 = none)", "Buzz-in",
            min=0, max=100000),
    Setting("show_next_in_line", "bool", True, "Show 'next in line' with time gaps after a buzz", "Buzz-in"),
    Setting("decision_window_ms", "int", 30, "Extra wait to find the fastest buzz (ms)", "Buzz-in", min=0, max=500, advanced=True),
    # --- Multiple choice A-D ---
    Setting("choice_time_s", "int", 20, "Answer time (seconds)", "Multiple choice", min=3, max=600),
    Setting("choice_answer_change", "choice", "locked", "Changing an answer", "Multiple choice",
            choices=(("locked", "Locked: first press counts"),
                     ("changeable", "Changeable until the time is up (last press counts)"))),
    Setting("choice_points", "choice", "speed", "Points", "Multiple choice",
            choices=(("speed", "Faster = more points"), ("fixed", "Fixed points"))),
    Setting("choice_points_max", "int", 1000, "Speed points: instant right answer", "Multiple choice",
            min=0, max=100000),
    Setting("choice_points_min", "int", 500, "Speed points: right answer at the last moment", "Multiple choice",
            min=0, max=100000),
    Setting("choice_fixed_points", "int", 1000, "Fixed points for a right answer", "Multiple choice",
            min=0, max=100000),
    Setting("choice_wrong_penalty", "int", 0, "Minus points for a wrong answer (0 = none)", "Multiple choice",
            min=0, max=100000),
    Setting("end_when_all_answered", "bool", True, "End the time early when everyone has answered",
            "Multiple choice"),
    Setting("choice_reveal", "choice", "host", "When the time is up", "Multiple choice",
            choices=(("host", "Wait for the host to reveal the answer"), ("auto", "Reveal the answer at once"))),
    Setting("show_answer_split", "bool", True, "After the reveal, show how many picked each answer",
            "Multiple choice"),
    # --- True / false ---
    Setting("truefalse_time_s", "int", 10, "Answer time (seconds)", "True / false", min=3, max=600),
    Setting("true_button", "choice", "A", "Button for TRUE", "True / false",
            choices=tuple((b, b) for b in BUTTONS)),
    Setting("false_button", "choice", "B", "Button for FALSE", "True / false",
            choices=tuple((b, b) for b in BUTTONS)),
    # --- Closest number (A-D ranges) ---
    Setting("number_points", "choice", "speed", "Points", "Closest number",
            choices=(("speed", "Faster = more points"), ("fixed", "Fixed points")),
            help="Point values, answer time and minus points: see Multiple choice."),
    Setting("number_near_points_pct", "int", 50, "A range next to the right one: % of the points (0 = none)",
            "Closest number", min=0, max=100),
    Setting("number_auto_ranges", "bool", False, "Make the A-D ranges automatically when a question has none",
            "Closest number",
            help="Even steps around the right number, with the right range in a different place each time."),
    # --- Picture reveal ---
    Setting("reveal_steps", "int", 8, "Steps until the picture is clear", "Picture reveal", min=2, max=20),
    Setting("reveal_step_s", "int", 3, "Seconds per step", "Picture reveal", min=1, max=30),
    Setting("reveal_points_max", "int", 1000, "Points for a right answer at the first step", "Picture reveal",
            min=0, max=100000),
    Setting("reveal_points_min", "int", 200, "Points for a right answer at the last step", "Picture reveal",
            min=0, max=100000),
    Setting("reveal_style", "choice", "pixels", "How the picture shows", "Picture reveal",
            choices=(("pixels", "Big pixels that get smaller"), ("tiles", "Tiles that uncover one by one"))),
    Setting("reveal_keeps_going", "bool", True, "After a wrong answer the picture keeps getting clearer",
            "Picture reveal"),
    # --- Teams ---
    Setting("teams", "int", 0, "Teams (0 = no teams, or 2 to 4)", "Teams", min=0, max=4,
            quiz_only=True,
            help="Each buzzer's glow band shows its team color. A right answer scores for the whole team."),
    Setting("team_pick", "choice", "host", "How players get a team", "Teams",
            choices=(("host", "The host puts them in teams (new players go to the smallest team)"),
                     ("buttons", "Players press A-D in the lobby (A = first team)")), quiz_only=True),
    Setting("team_names", "text", "Red team,Blue team,Yellow team,Green team", "Team names (a comma between them)",
            "Teams", quiz_only=True),
    Setting("team_colors", "text", ",".join(c for c in ("#e0454c", "#3d8bfd", "#f2c94c", "#3a9a57")),
            "Team colors", "Teams", quiz_only=True),
    Setting("team_choice_score", "choice", "sum", "Team points for A-D questions", "Teams",
            choices=(("sum", "All its members' points added up"),
                     ("average", "The members' average (fair for teams of different sizes)"),
                     ("best", "Its best member's points"))),
    Setting("team_one_buzz", "bool", True, "One try per team: after a wrong buzz-in answer the whole team sits out",
            "Teams", help="Off: teammates may buzz again after a wrong answer. A steal always goes to another team."),
    # --- Kind of round (set per round in the round's panel) ---
    Setting("round_kind", "choice", "normal", "Kind of round", "Kind of round",
            choices=(("normal", "Normal round"), ("speed", "Speed round"), ("wager", "Final wager"),
                     ("elimination", "Elimination (last one standing)"), ("lightning", "Lightning bonus")),
            round_only=True),
    # --- Speed round ---
    Setting("speed_round_s", "int", 90, "Round clock (seconds for the whole round)", "Speed round", min=10, max=1800,
            round_only=True, help="When it runs out, the round ends and the scoreboard shows."),
    Setting("speed_question_s", "int", 8, "Time per question (seconds)", "Speed round", min=3, max=120,
            round_only=True),
    Setting("speed_points", "int", 300, "Points for a right answer", "Speed round", min=0, max=100000,
            round_only=True),
    Setting("speed_auto_reveal_s", "int", 2, "Show the answer for (seconds)",
            "Speed round", min=0, max=10, round_only=True),
    Setting("speed_skip_unanswered", "bool", True, "Buzz-in: skip the question when nobody buzzes in time",
            "Speed round", round_only=True,
            help="Off: a buzz-in question waits for a buzz; only the round clock counts."),
    # --- Final wager ---
    Setting("wager_steps", "text", "10,25,50,100", "Bets for A-D (% of the points, a comma between them)",
            "Final wager", round_only=True,
            help="100 = all in. 2 to 4 numbers from 1 to 100. A right answer wins the bet, a wrong answer or no answer loses it."),
    Setting("wager_bet_time_s", "int", 20, "Time to bet (seconds)", "Final wager", min=3, max=600, round_only=True),
    Setting("wager_no_bet", "choice", "zero", "A player who doesn't bet in time", "Final wager",
            choices=(("zero", "Bets nothing"), ("smallest", "Bets the smallest amount (A)")), round_only=True),
    Setting("wager_negative_scores", "bool", False, "Scores can go below 0", "Final wager", round_only=True),
    Setting("wager_min_points", "int", 0, "Bet from at least this many points (0 = off)",
            "Final wager", min=0, max=100000, round_only=True,
            help="So players near 0 can still win something back."),
    Setting("wager_teams", "choice", "team", "Teams: who bets", "Final wager",
            choices=(("team", "The team bets and answers together (one bet, one answer per team)"),
                     ("each", "Every player bets their own points and answers alone")), round_only=True,
            help="Together: the first press of any member counts (the last one when answers can be changed)."),
    # --- Elimination ---
    Setting("lives", "int", 3, "Lives per player", "Elimination", min=1, max=9, round_only=True),
    Setting("lose_life_on", "choice", "wrong", "A player loses a life", "Elimination",
            choices=(("wrong", "For a wrong answer"),
                     ("wrong_or_no_answer", "For a wrong answer, or no answer to an A-D question")), round_only=True),
    Setting("elimination_end", "choice", "last_one", "The round ends", "Elimination",
            choices=(("last_one", "As soon as one player is left (last one standing)"),
                     ("round_end", "After all its questions (the most lives left wins)")), round_only=True,
            help="Teams: the last team with a player left wins. When everyone left would be out at once, nobody loses a life."),
    Setting("out_players_watch", "bool", True, "Players who are out just watch (their buzzer goes dark)", "Elimination",
            round_only=True, help="Off: they keep answering for points, but can't win the round."),
    Setting("elimination_win_points", "int", 500, "Points for the winner (0 = none)", "Elimination", min=0, max=100000,
            round_only=True),
    # --- Lightning bonus ---
    Setting("lightning_player", "choice", "leader", "Who plays", "Lightning bonus",
            choices=(("leader", "The leader (most points)"), ("host_picks", "The host picks a player")), round_only=True,
            help="Teams: a whole team plays (the leading team, or the one the host picks); the first press counts."),
    Setting("lightning_questions", "int", 5, "How many questions (from the round's start)", "Lightning bonus",
            min=1, max=20, round_only=True),
    Setting("lightning_time_s", "int", 6, "Time per question (seconds)", "Lightning bonus", min=3, max=60,
            round_only=True),
    Setting("lightning_start_pot", "int", 200, "Points for the first right answer (each right answer after it doubles the pot)",
            "Lightning bonus", min=10, max=100000, round_only=True),
    Setting("lightning_wrong", "choice", "lose_pot", "A wrong answer (or no answer)", "Lightning bonus",
            choices=(("lose_pot", "Ends the bonus, and the pot is lost"),
                     ("keep_pot", "Ends the bonus; the player keeps the pot")), round_only=True),
    Setting("lightning_auto_next_s", "int", 3, "Show the answer for (seconds, 0 = the host moves on)",
            "Lightning bonus", min=0, max=10, round_only=True),
    # --- Show flow ---
    Setting("scoreboard_when", "choice", "after_round", "Show the scoreboard", "Show",
            choices=(("after_round", "After each round"), ("after_question", "After each question"),
                     ("on_command", "Only when the host asks"))),
    Setting("join_mode", "choice", "press_to_join", "How players join", "Show",
            choices=(("press_to_join", "Press to join; host types names; colors stay"),
                     ("fixed_numbers", "Fixed numbers (Player 1-10); names optional")), quiz_only=True),
    Setting("theme", "text", "pixel", "Look", "Show", quiz_only=True),
    Setting("sounds", "bool", True, "Sounds", "Show", quiz_only=True),
    Setting("volume", "int", 80, "Volume (%)", "Show", min=0, max=100, quiz_only=True),
)

BY_KEY = {s.key: s for s in SETTINGS}


def defaults() -> dict:
    return {s.key: s.default for s in SETTINGS}


def check_value(s: Setting, value: Any) -> str | None:
    """Return an error text, or None if the value is fine."""
    if s.kind == "bool":
        return None if isinstance(value, bool) else "must be true or false"
    if s.kind == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            return "must be a whole number"
        if s.min is not None and value < s.min:
            return f"must be at least {s.min}"
        if s.max is not None and value > s.max:
            return f"must be at most {s.max}"
        return None
    if s.kind == "choice":
        allowed = [c[0] for c in s.choices]
        return None if value in allowed else "has a value this version doesn't know"
    if s.kind == "text":
        return None if isinstance(value, str) and value.strip() else "can't be empty"
    return "unknown setting kind"


def resolve(given: dict | None) -> tuple[dict, list[str]]:
    """Merge a quiz's settings over the defaults. Bad values fall back to the default (with a warning),
    unknown keys are kept (a newer version may know them) and reported."""
    out = defaults()
    warnings: list[str] = []
    for key, value in (given or {}).items():
        s = BY_KEY.get(key)
        if s is None:
            out[key] = value
            warnings.append("A setting this version doesn't know was skipped.")
            continue
        if s.round_only:
            warnings.append(f"{s.label} only works in a round's own rules; skipped")
            continue
        err = check_value(s, value)
        if err:
            warnings.append(f"{s.label} {err}; using the standard value")
        else:
            out[key] = value
    if out["choice_points_min"] > out["choice_points_max"]:
        warnings.append("Speed points were the wrong way round; swapped.")
        out["choice_points_min"], out["choice_points_max"] = out["choice_points_max"], out["choice_points_min"]
    if out["reveal_points_min"] > out["reveal_points_max"]:
        warnings.append("Picture reveal points were the wrong way round; swapped.")
        out["reveal_points_min"], out["reveal_points_max"] = out["reveal_points_max"], out["reveal_points_min"]
    if out["true_button"] == out["false_button"]:
        warnings.append("TRUE and FALSE had the same button; now A and B.")
        out["true_button"], out["false_button"] = "A", "B"
    if out["teams"] == 1:
        warnings.append("Teams is set to 1, so teams are off (use 0, or 2 to 4).")
        out["teams"] = 0
    return out, warnings


TEAM_DEFAULT_NAMES = BY_KEY["team_names"].default.split(",")
TEAM_DEFAULT_COLORS = BY_KEY["team_colors"].default.split(",")
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def team_list(s: dict) -> list[dict]:
    """The teams in play ([] = no teams): name and color per team, from team_names / team_colors. A missing or
    bad name or color falls back to the standard one for that place."""
    n = s.get("teams") or 0
    if n < 2:
        return []
    names = [" ".join(x.split())[:24] for x in str(s.get("team_names") or "").split(",")]
    colors = [x.strip() for x in str(s.get("team_colors") or "").split(",")]
    out = []
    for i in range(min(n, 4)):
        name = names[i] if i < len(names) and names[i] else TEAM_DEFAULT_NAMES[i]
        color = colors[i] if i < len(colors) and _HEX.match(colors[i]) else TEAM_DEFAULT_COLORS[i]
        out.append({"index": i, "name": name, "color": color.lower()})
    return out


def resolve_round(base: dict, given) -> tuple[dict, dict, list[str]]:
    """A round's own rules over the quiz's (already resolved) settings. Returns (merged settings, the valid
    overrides to keep, warnings). Bad values and quiz-wide settings (look, sounds, joining) are left out."""
    out = dict(base)
    keep: dict = {}
    warnings: list[str] = []
    if given is None:
        return out, keep, warnings
    if not isinstance(given, dict):
        return out, keep, ["its rules can't be read; using the Quiz settings"]
    for key, value in given.items():
        s = BY_KEY.get(key)
        if s is None:
            warnings.append("A setting this version doesn't know was skipped.")
            continue
        if s.quiz_only:
            warnings.append(f"{s.label} is set for the whole quiz, not per round; ignored")
            continue
        err = check_value(s, value)
        if err:
            warnings.append(f"{s.label} {err}; using the quiz setting")
            continue
        out[key] = value
        keep[key] = value
    if out["choice_points_min"] > out["choice_points_max"]:
        out["choice_points_min"], out["choice_points_max"] = out["choice_points_max"], out["choice_points_min"]
    if out["reveal_points_min"] > out["reveal_points_max"]:
        out["reveal_points_min"], out["reveal_points_max"] = out["reveal_points_max"], out["reveal_points_min"]
    if out["true_button"] == out["false_button"]:
        warnings.append("TRUE and FALSE had the same button in a round; using the quiz's buttons")
        out["true_button"], out["false_button"] = base["true_button"], base["false_button"]
    if "wager_steps" in keep and parse_wager_steps(keep["wager_steps"]) is None:
        warnings.append(f"{BY_KEY['wager_steps'].label} must be 2 to 4 numbers from 1 to 100; using {BY_KEY['wager_steps'].default}")
        del keep["wager_steps"]
        out["wager_steps"] = base["wager_steps"]
    return out, keep, warnings


def parse_wager_steps(text) -> list[int] | None:
    """"10,25,50,100" -> [10, 25, 50, 100] (the % a player bets with A-D), or None when it isn't 2-4 numbers 1-100."""
    try:
        steps = [int(x) for x in str(text).replace(" ", "").replace("%", "").split(",") if x != ""]
    except ValueError:
        return None
    return steps if 2 <= len(steps) <= 4 and all(1 <= x <= 100 for x in steps) else None


def wager_steps(s: dict) -> list[int]:
    return parse_wager_steps(s.get("wager_steps")) or parse_wager_steps(BY_KEY["wager_steps"].default)


def apply_round_kind(s: dict) -> dict:
    """A speed round's own rules win over the normal ones: fixed points, short times, the answer shown at once.
    Returns s itself for the other kinds (the modes read these, so a speed round needs no mode of its own).
    A lightning bonus: the short answer time, one press counts, the answer shown at once."""
    if s.get("round_kind") == "lightning":
        s = dict(s)
        secs = s["lightning_time_s"]
        s.update(choice_time_s=secs, truefalse_time_s=secs, choice_reveal="auto", choice_answer_change="locked",
                 end_when_all_answered=True, answer_countdown=True, answer_countdown_s=secs)
        return s
    if s.get("round_kind") != "speed":
        return s
    s = dict(s)
    secs, pts = s["speed_question_s"], s["speed_points"]
    s.update(choice_time_s=secs, truefalse_time_s=secs, choice_points="fixed", choice_fixed_points=pts,
             number_points="fixed", buzz_points=pts, buzz_opens="on_show", choice_reveal="auto",
             buzz_time_limit_s=secs if s["speed_skip_unanswered"] else 0)
    return s


def only_changed(full: dict) -> dict:
    """What a quiz file stores: only values that differ from the defaults."""
    d = defaults()
    return {k: v for k, v in full.items() if k not in d or d[k] != v}


def table() -> list[dict]:
    return [s.describe() for s in SETTINGS]

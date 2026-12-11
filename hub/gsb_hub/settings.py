"""Per-quiz settings: ONE table holds every game rule with its default.

Every rule is a setting (never hard-coded). The editor builds its settings page from SETTINGS,
and resolve() validates a quiz's settings and fills in defaults.
Adding a rule = one Setting(...) line here + the code that reads it.
"""
from __future__ import annotations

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

    def describe(self) -> dict:
        d = {"key": self.key, "kind": self.kind, "default": self.default, "label": self.label,
             "group": self.group, "help": self.help, "advanced": self.advanced}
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
            choices=(("lock_out_player", "Others can buzz; the wrong player is locked out for this question"),
                     ("reopen_all", "Everyone can buzz again"),
                     ("end_question", "Question over"))),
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
    Setting("show_next_in_line", "bool", True, "Show 'next in line' with time gaps after a buzz", "Buzz-in"),
    Setting("decision_window_ms", "int", 30, "Wait this long after the first buzz arrives before picking "
            "the fastest (radio delay allowance)", "Buzz-in", min=0, max=500, advanced=True),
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
    # --- Show flow ---
    Setting("scoreboard_when", "choice", "after_round", "Show the scoreboard", "Show",
            choices=(("after_round", "After each round"), ("after_question", "After each question"),
                     ("on_command", "Only when the host asks"))),
    Setting("join_mode", "choice", "press_to_join", "How players join", "Show",
            choices=(("press_to_join", "Press to join; the host types the name; each buzzer keeps its color"),
                     ("fixed_numbers", "Fixed numbers (Player 1-10); names optional"))),
    Setting("theme", "text", "primetime", "Look (theme folder)", "Show"),
    Setting("sounds", "bool", True, "Sounds", "Show"),
    Setting("volume", "int", 80, "Volume (%)", "Show", min=0, max=100),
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
        return None if value in allowed else "must be one of: " + ", ".join(allowed)
    if s.kind == "text":
        return None if isinstance(value, str) and value.strip() else "must be a non-empty text"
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
            warnings.append(f"unknown setting '{key}' (kept, not used)")
            continue
        err = check_value(s, value)
        if err:
            warnings.append(f"setting '{key}' {err}; using default {s.default!r}")
        else:
            out[key] = value
    if out["choice_points_min"] > out["choice_points_max"]:
        warnings.append("choice_points_min is above choice_points_max; swapped")
        out["choice_points_min"], out["choice_points_max"] = out["choice_points_max"], out["choice_points_min"]
    if out["true_button"] == out["false_button"]:
        warnings.append("true_button and false_button are the same; using A and B")
        out["true_button"], out["false_button"] = "A", "B"
    return out, warnings


def only_changed(full: dict) -> dict:
    """What a quiz file stores: only values that differ from the defaults."""
    d = defaults()
    return {k: v for k, v in full.items() if k not in d or d[k] != v}


def table() -> list[dict]:
    return [s.describe() for s in SETTINGS]

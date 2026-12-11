"""Game modes. One file per question type; a new type = a new mode class + an entry in MODES."""
from __future__ import annotations

from .buzz import BuzzMode
from .choice import ChoiceMode, TrueFalseMode

MODES = {"buzz": BuzzMode, "choice": ChoiceMode, "truefalse": TrueFalseMode}


def make_mode(game, question: dict):
    return MODES[question["type"]](game, question)

"""Game modes. One file per question type; a new type = a new mode class + an entry in MODES.
The kind of round can change how a question plays: in a final wager round the A-D question types get the betting
step in front (WagerMixin); in a lightning bonus one player plays them for a pot (lightning.py); a speed round only
changes the rules (settings.apply_round_kind) and the engine's flow; an elimination round is the engine's lives
(Game.lose_lives, Game.benched) on top of the normal modes."""
from __future__ import annotations

from ..quiz import LIGHTNING_TYPES, WAGER_TYPES
from .buzz import BuzzMode
from .choice import ChoiceMode, TrueFalseMode
from .number import NumberMode
from .picture_reveal import PictureRevealMode
from .lightning import LightningBuzzMixin, LightningChoiceMixin
from .wager import WagerMixin

MODES = {"buzz": BuzzMode, "choice": ChoiceMode, "truefalse": TrueFalseMode, "number": NumberMode,
         "picture_reveal": PictureRevealMode}

_WAGER = {}
_LIGHTNING = {}


def lightning_class(cls):
    """The question type's own mode played by one player (or team) for the lightning bonus pot."""
    if cls not in _LIGHTNING:
        mixin = LightningChoiceMixin if issubclass(cls, ChoiceMode) else LightningBuzzMixin
        _LIGHTNING[cls] = type("Lightning" + cls.__name__, (mixin, cls), {})
    return _LIGHTNING[cls]


def plays_lightning(qtype: str) -> bool:
    """Question types one player can play in a lightning bonus (a picture reveal plays as usual for everyone)."""
    return qtype in LIGHTNING_TYPES


def wager_class(cls):
    """The question type's own mode with the betting step in front (made once per type)."""
    if cls not in _WAGER:
        _WAGER[cls] = type("Wager" + cls.__name__, (WagerMixin, cls), {})
    return _WAGER[cls]


def takes_bets(qtype: str) -> bool:
    """Question types that take a bet in a final wager round (the A-D ones). Buzz-in questions play as usual."""
    return qtype in WAGER_TYPES


def make_mode(game, question: dict, round_kind: str = "normal"):
    cls = MODES[question["type"]]
    if round_kind == "wager" and takes_bets(question["type"]):
        cls = wager_class(cls)
    elif round_kind == "lightning" and plays_lightning(question["type"]):
        cls = lightning_class(cls)
    return cls(game, question)

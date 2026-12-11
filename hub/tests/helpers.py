"""Test helpers: fake clock, test quizzes, a game with paired players. Test data only (never user data)."""
from __future__ import annotations

import copy
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gsb_hub.engine import Game  # noqa: E402
from gsb_hub import quiz as quiz_mod  # noqa: E402

FAKE_PASSWORD = "test-pass-not-real"


class FakeClock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self):
        return self.t

    def advance(self, s: float):
        self.t += s


def mac(i: int) -> str:
    return f"24:6F:28:00:00:{i:02X}"


SAMPLE_QUIZ = {
    "format": 1,
    "title": "Test quiz",
    "settings": {},
    "rounds": [
        {"title": "Round 1", "questions": [
            {"id": "b1", "type": "buzz", "text": "Buzz question 1?", "answer": "Saturn", "notes": "host only"},
            {"id": "b2", "type": "buzz", "text": "Buzz question 2?", "answer": "Two"},
        ]},
        {"title": "Round 2", "questions": [
            {"id": "c1", "type": "choice", "text": "Choice?", "options": ["Horse", "Cat", "Rabbit", "Dolphin"],
             "correct": "A"},
            {"id": "t1", "type": "truefalse", "text": "True or false?", "correct": False},
        ]},
    ],
}


def sample_quiz(**settings) -> dict:
    q = copy.deepcopy(SAMPLE_QUIZ)
    q["settings"] = dict(settings)
    norm, errors, _ = quiz_mod.normalize(q)
    assert not errors, errors
    norm["_id"] = "test-quiz"
    return norm


def make_game(players: int = 3, start: bool = False, **settings):
    """A game with N paired players who joined in the lobby. Returns (game, clock)."""
    clock = FakeClock()
    g = Game(clock=clock, dev=True)
    g.set_pairs({mac(i): i for i in range(1, players + 1)})
    g.load_quiz(sample_quiz(**settings))
    g.radio_event({"ev": "hello", "role": "hub_radio", "proto": 1, "fw": "t", "boot": "b0", "new_boot": True})
    for i in range(1, players + 1):
        press(g, i, rnd=0, t_us=None, press_no=i)
    g.take_outbox()
    if start:
        g.handle("start")
    return g, clock


_press_counter = [1000]


def press(g: Game, bid: int, btn: str = "dome", t_us=0, rnd=None, press_no=None):
    if rnd is None:
        rnd = g.mode.round_id if g.mode else 0
    if press_no is None:
        _press_counter[0] += 1
        press_no = _press_counter[0]
    g.radio_event({"ev": "press", "n": 1, "bid": bid, "mac": mac(bid), "round": rnd, "btn": btn,
                   "t_us": t_us, "press_no": press_no, "rssi": -50})


def scores(g: Game) -> dict:
    return {pid: p.score for pid, p in g.players.items()}


class TempDir:
    def __init__(self, prefix="gsb_hub_test_"):
        self.path = tempfile.mkdtemp(prefix=prefix)

    def cleanup(self):
        shutil.rmtree(self.path, ignore_errors=True)


def write_quiz(data_dir: str, quiz_id: str = "test-quiz", **settings) -> str:
    q = copy.deepcopy(SAMPLE_QUIZ)
    q["settings"] = dict(settings)
    folder = os.path.join(data_dir, "quizzes", quiz_id)
    quiz_mod.save(folder, q)
    return folder

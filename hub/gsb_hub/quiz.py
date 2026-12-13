"""Quiz file format: one folder per quiz with quiz.json + media/.

quiz.json:
{ "format": 1, "title": "...", "settings": {only values that differ from the defaults},
  "rounds": [ { "title": "...", "settings": {optional: this round's own rules over the quiz settings},
                "questions": [ question, ... ] } ] }

question:
  common: id, type ("buzz" | "choice" | "truefalse" | "number" | "picture_reveal"), text, picture, sound,
          notes (host only), points (null = quiz setting), time (seconds, null = quiz setting)
  buzz:      answer (text shown to the host, and on screen after the reveal)
  choice:    options [2-4 texts, A..D], correct ("A".."D")
  truefalse: correct (true/false)
  number:    answer (a number), ranges [2-4 {"from", "to"}, A..D, low to high; see numranges.py]
             (ranges may be left out when the setting number_auto_ranges is on: the hub makes them)
  picture_reveal: picture (required, starts blurry and gets sharper), answer (text, as buzz)
  category (optional text): in a final wager round, shown while the players bet (empty = the round's name)
A picture / sound round is any question with picture and/or sound; its type decides how it is answered.
The kind of round is a round rule: "settings": {"round_kind": "speed" | "wager" | "elimination" | "lightning", ...}
(see settings.py).
Unknown fields are kept so newer files survive an older hub.
"""
from __future__ import annotations

import json
import os
import re
import tempfile

from . import numranges
from . import settings as settings_mod

FORMAT = 1
TYPES = ("buzz", "choice", "truefalse", "number", "picture_reveal")
WAGER_TYPES = ("choice", "truefalse", "number")       # the A-D types that take a bet in a final wager round
LIGHTNING_TYPES = ("buzz", "choice", "truefalse", "number")   # the types one player can play in a lightning bonus
# (WAGER_TYPES and LIGHTNING_TYPES are also what the modes go by: modes/__init__.py)
LETTERS = ("A", "B", "C", "D")
_ID_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class QuizError(Exception):
    pass


def _media_ok(path) -> bool:
    if path is None:
        return True
    if not isinstance(path, str) or not path:
        return False
    norm = path.replace("\\", "/")
    return (not norm.startswith("/") and ".." not in norm.split("/") and ":" not in norm)


def normalize(data: dict) -> tuple[dict, list[str], list[str]]:
    """Check a quiz dict. Returns (quiz, errors, warnings). Errors make the quiz unusable."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {}, ["This quiz is damaged; make it again in the editor."], []
    fmt = data.get("format", FORMAT)
    if not isinstance(fmt, int) or fmt > FORMAT:
        errors.append("This quiz needs a newer version: update the hub (host page).")
    quiz = dict(data)
    quiz["format"] = FORMAT
    quiz["title"] = str(data.get("title") or "Untitled quiz")
    given = data.get("settings") or {}
    if not isinstance(given, dict):
        errors.append("The quiz settings are damaged; make the quiz again in the editor.")
        given = {}
    quiz["settings"] = given
    base, w = settings_mod.resolve(given)
    warnings.extend(w)
    rounds = data.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        errors.append("The quiz needs at least one round.")
        rounds = []
    seen_ids = set()
    out_rounds = []
    for ri, rnd in enumerate(rounds):
        where_r = f"Round {ri + 1}"
        if not isinstance(rnd, dict):
            errors.append(f"{where_r}: this round is damaged; make it again in the editor")
            continue
        r = dict(rnd)
        r["title"] = str(rnd.get("title") or f"Round {ri + 1}")
        rules = base
        if "settings" in rnd:
            rules, keep, w = settings_mod.resolve_round(base, rnd.get("settings"))
            warnings.extend(f"{where_r}: {x}" for x in w)
            if keep:
                r["settings"] = keep
            else:
                r.pop("settings", None)
        qs = rnd.get("questions")
        if not isinstance(qs, list) or not qs:
            errors.append(f"{where_r}: needs at least one question")
            qs = []
        out_qs = []
        for qi, q in enumerate(qs):
            where = f"{where_r}, question {qi + 1}"
            if not isinstance(q, dict):
                errors.append(f"{where}: this question is damaged; make it again in the editor")
                continue
            q = dict(q)
            qid = q.get("id") or f"r{ri + 1}q{qi + 1}"
            if not isinstance(qid, str) or not _ID_OK.match(qid) or qid in seen_ids:
                errors.append(f"{where}: this question is damaged; make it again in the editor")
            seen_ids.add(qid)
            q["id"] = qid
            t = q.get("type")
            if t not in TYPES:
                errors.append(f"{where}: this question is damaged; make it again in the editor")
            text = q.get("text")
            if not (isinstance(text, str) and text.strip()) and not q.get("picture") and not q.get("sound"):
                errors.append(f"{where}: add a question text, a picture or a sound")
            q["text"] = text if isinstance(text, str) else ""
            for m in ("picture", "sound"):
                q.setdefault(m, None)
                if not _media_ok(q[m]):
                    errors.append(f"{where}: the {m} must be in the quiz's media folder")
            for num in ("points", "time"):
                v = q.get(num)
                if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
                    errors.append(f"{where}: {'points' if num == 'points' else 'answer time'} must be a whole number of 0 or more (or empty)")
                q.setdefault(num, None)
            q.setdefault("notes", "")
            if "category" in q and not isinstance(q["category"], str):
                q["category"] = ""
            if rules["round_kind"] == "wager" and t in TYPES and t not in WAGER_TYPES:
                warnings.append(f"{where}: in a final wager round only A-D questions take bets; this one plays as usual")
            if rules["round_kind"] == "lightning" and t in TYPES and t not in LIGHTNING_TYPES:
                warnings.append(f"{where}: a picture reveal can't be a lightning bonus question; it plays as usual for everyone")
            if t == "buzz":
                q.setdefault("answer", "")
            elif t == "choice":
                opts = q.get("options")
                if not isinstance(opts, list) or not 2 <= len(opts) <= 4 or \
                        not all(isinstance(o, str) and o.strip() for o in opts):
                    errors.append(f"{where}: fill in 2 to 4 answers")
                    opts = opts if isinstance(opts, list) else []
                c = q.get("correct")
                if c not in LETTERS[:max(len(opts), 0)]:
                    errors.append(f"{where}: pick the right answer ({', '.join(LETTERS[:len(opts)]) or 'A-D'})")
            elif t == "truefalse":
                if not isinstance(q.get("correct"), bool):
                    errors.append(f"{where}: pick the right answer (true or false)")
            elif t == "number":
                ans, rngs = q.get("answer"), q.get("ranges")
                if not numranges.is_num(ans):
                    errors.append(f"{where}: type the right number")
                elif numranges.too_precise(ans):
                    errors.append(f"{where}: {numranges.too_precise_msg(ans)}")
                if not rngs and rules["number_auto_ranges"]:
                    pass                    # the hub makes the ranges when the question starts
                elif not rngs:
                    errors.append(f"{where}: fill in the A-D ranges (or press \"Make ranges\")")
                else:
                    bad = numranges.problem(rngs)
                    if bad:
                        errors.append(f"{where}: {bad}")
                    elif numranges.is_num(ans) and numranges.index_of(rngs, ans) is None:
                        errors.append(f"{where}: the right number {numranges.fmt(ans)} is in none of the ranges")
            elif t == "picture_reveal":
                q.setdefault("answer", "")
                if not q.get("picture"):
                    errors.append(f"{where}: add the picture to reveal")
            out_qs.append(q)
        r["questions"] = out_qs
        out_rounds.append(r)
    quiz["rounds"] = out_rounds
    return quiz, errors, warnings


def load(folder: str) -> dict:
    """Load and check a quiz folder. Raises QuizError listing every problem."""
    path = os.path.join(folder, "quiz.json")
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise QuizError(f"no quiz.json in {folder}")
    except (OSError, ValueError) as e:
        raise QuizError(f"cannot read {path}: {e}")
    quiz, errors, warnings = normalize(data)
    if errors:
        raise QuizError("; ".join(errors))
    quiz["_id"] = os.path.basename(os.path.normpath(folder))
    quiz["_folder"] = folder
    quiz["_warnings"] = warnings
    return quiz


def save(folder: str, quiz: dict) -> None:
    """Write quiz.json atomically (temp file + rename). Fields starting with '_' are not stored."""
    os.makedirs(folder, exist_ok=True)
    data = {k: v for k, v in quiz.items() if not k.startswith("_")}
    data["format"] = FORMAT
    data["settings"] = settings_mod.only_changed(settings_mod.resolve(data.get("settings"))[0])
    atomic_write_json(os.path.join(folder, "quiz.json"), data)


def atomic_write_json(path: str, data) -> None:
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def list_quizzes(quiz_root: str) -> list[dict]:
    out = []
    if not os.path.isdir(quiz_root):
        return out
    for name in sorted(os.listdir(quiz_root)):
        folder = os.path.join(quiz_root, name)
        if not os.path.isfile(os.path.join(folder, "quiz.json")) or not _ID_OK.match(name):
            continue
        try:
            q = load(folder)
            out.append({"id": name, "title": q["title"], "ok": True,
                        "questions": sum(len(r["questions"]) for r in q["rounds"])})
        except QuizError as e:
            out.append({"id": name, "title": name, "ok": False, "error": str(e)})
    return out


def valid_id(quiz_id) -> bool:
    return isinstance(quiz_id, str) and bool(_ID_OK.match(quiz_id))

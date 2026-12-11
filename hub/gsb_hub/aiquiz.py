"""Optional: make a quiz draft with the owner's own Anthropic API key (needs internet on the box: a LAN cable).

The key:
- lives only in DATA/config/anthropic.json (mode 0600) on the box: not in quiz exports, the repo or the image
- is never sent back to a page, never in the live state, logs or error texts (only a hint like "sk-ant-...a1B2")
- is sent only to API_URL (https, normal certificate checks); there is no setting to change where it goes

The answer comes back as JSON in a fixed shape (structured outputs, SCHEMA), is turned into our quiz format and
checked by quiz.normalize, the same checks as every other quiz. Standard library only (urllib).
"""
from __future__ import annotations

import json
import os
import re
import ssl
import tempfile
import threading
import urllib.error
import urllib.request

from . import quiz as quiz_mod

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
DEFAULT_MODEL = "claude-opus-5-5"
MAX_TOKENS = 16000
TIMEOUT_S = 240
MAX_QUESTIONS = 40
MAX_ROUNDS = 8
KEY_FILE = "anthropic.json"
_KEY_OK = re.compile(r"^sk-ant-[A-Za-z0-9_-]{4,300}$")
_MODEL_OK = re.compile(r"^[a-z0-9][a-z0-9.-]{2,63}$")
TYPES = ("buzz", "choice", "truefalse")

# shared with the editor (tools/make_editor_files.py puts them in data.js for the copy-paste instruction)
LEVELS = [
    {"id": "kids-young", "label": "Kids 6-9: very easy", "prompt": "children aged 6 to 9, very easy"},
    {"id": "kids", "label": "Kids 10-13: easy", "prompt": "children aged 10 to 13, easy"},
    {"id": "family", "label": "Family: mixed ages", "prompt": "a family with mixed ages, mostly easy with a few harder ones"},
    {"id": "adults-easy", "label": "Adults: easy", "prompt": "adults, easy"},
    {"id": "adults", "label": "Adults: medium", "prompt": "adults, medium difficulty"},
    {"id": "adults-hard", "label": "Adults: hard", "prompt": "adults, hard"},
    {"id": "experts", "label": "Experts: very hard", "prompt": "experts on the topic, very hard"},
]
LANGUAGES = ["English", "Danish", "German", "Swedish", "Norwegian", "Dutch", "French", "Spanish"]
QUALITY_RULES = [
    "Questions are shown on a big screen, so keep them short (about 120 characters at most).",
    "Facts must be correct and have one clear answer. No trick questions.",
    "Multiple choice: 2 to 4 options, exactly one right; vary which letter is right.",
    "Notes are only seen by the host: other answers to accept, or a short fun fact.",
    "If a picture or a sound clip would make a question better, describe it as a media idea "
    "(what to show or play). Never invent file names.",
]

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["title", "rounds"],
    "properties": {
        "title": {"type": "string"},
        "rounds": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["title", "questions"],
            "properties": {
                "title": {"type": "string"},
                "questions": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["type", "text", "answer", "options", "correct", "notes", "media_idea"],
                    "properties": {
                        "type": {"type": "string", "enum": list(TYPES)},
                        "text": {"type": "string"},
                        "answer": {"type": "string"},
                        "options": {"type": "array", "items": {"type": "string"}},
                        "correct": {"type": "string", "enum": ["A", "B", "C", "D", "true", "false", ""]},
                        "notes": {"type": "string"},
                        "media_idea": {"type": "string"},
                    }}},
            }}},
    },
}

SYSTEM = ("You write quizzes for a live game show where players have buzzers. Answer in the given JSON shape.\n"
          "Fields per question:\n"
          "- type: buzz (players buzz in and answer out loud), choice (multiple choice), truefalse\n"
          "- text: the question\n"
          "- answer: buzz only, the right answer in a few words; empty for the other types\n"
          "- options: choice only, the answer options in order A, B, C, D; empty list for the other types\n"
          "- correct: choice: the letter of the right option; truefalse: \"true\" or \"false\"; buzz: empty\n"
          "- notes: for the host only; media_idea: empty unless a picture or sound would help\n"
          "Rules:\n" + "\n".join("- " + r for r in QUALITY_RULES))


class AIError(Exception):
    """A plain message for the person at the editor (never contains the key)."""


# ---------------------------------------------------------------- the key
class KeyStore:
    def __init__(self, config_dir: str):
        self.dir = config_dir
        self.path = os.path.join(config_dir, KEY_FILE)
        self.lock = threading.Lock()

    def _read(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, d: dict) -> None:
        os.makedirs(self.dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=self.dir)      # created 0600
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(d, f)
                f.flush()
                os.fsync(f.fileno())
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def key(self) -> str | None:
        k = self._read().get("key")
        return k if isinstance(k, str) and _KEY_OK.match(k) else None

    def model(self) -> str:
        m = self._read().get("model")
        return m if isinstance(m, str) and _MODEL_OK.match(m) else DEFAULT_MODEL

    def info(self) -> dict:
        k = self.key()
        return {"has_key": bool(k), "hint": ("sk-ant-…" + k[-4:]) if k else None, "model": self.model(),
                "default_model": DEFAULT_MODEL, "max_questions": MAX_QUESTIONS}

    def set_key(self, key) -> dict:
        key = key.strip() if isinstance(key, str) else ""
        if not _KEY_OK.match(key):
            raise AIError("That doesn't look like an Anthropic API key (it starts with sk-ant-).")
        with self.lock:
            d = self._read()
            d["key"] = key
            self._write(d)
        return self.info()

    def set_model(self, model) -> dict:
        model = model.strip() if isinstance(model, str) else ""
        if model and not _MODEL_OK.match(model):
            raise AIError("Model names use small letters, digits, dots and dashes (for example " + DEFAULT_MODEL + ").")
        with self.lock:
            d = self._read()
            if model and model != DEFAULT_MODEL:
                d["model"] = model
            else:
                d.pop("model", None)
            self._write(d)
        return self.info()

    def remove_key(self) -> dict:
        with self.lock:
            d = self._read()
            d.pop("key", None)
            if d:
                self._write(d)
            else:
                try:                                   # overwrite before deleting
                    self._write({"key": ""})
                    os.remove(self.path)
                except OSError:
                    pass
        return self.info()

    def scrub(self, text: str) -> str:
        k = self.key()
        return text.replace(k, "[key]") if k and text else text


# ---------------------------------------------------------------- request and answer
def check_options(opts) -> dict:
    if not isinstance(opts, dict):
        raise AIError("bad request")
    topic = str(opts.get("topic") or "").strip()
    if not topic:
        raise AIError("Write a topic first.")
    if len(topic) > 300:
        raise AIError("The topic is too long (300 characters at most).")
    try:
        count = int(opts.get("count") or 10)
        rounds = int(opts.get("rounds") or 1)
    except (TypeError, ValueError):
        raise AIError("Number of questions and rounds must be numbers.")
    if not 1 <= count <= MAX_QUESTIONS:
        raise AIError(f"Ask for 1 to {MAX_QUESTIONS} questions at a time.")
    rounds = max(1, min(rounds, MAX_ROUNDS, count))
    types = [t for t in (opts.get("types") or []) if t in TYPES] or list(TYPES)
    level = next((lv for lv in LEVELS if lv["id"] == opts.get("level")), LEVELS[4])
    language = str(opts.get("language") or "English").strip()[:40] or "English"
    return {"topic": topic, "count": count, "rounds": rounds, "types": types, "level": level, "language": language}


TYPE_WORDS = {"buzz": "buzz-in", "choice": "multiple choice", "truefalse": "true or false"}


def build_request(o: dict, model: str) -> dict:
    user = (f"Make a quiz.\nTopic: {o['topic']}\nPlayers: {o['level']['prompt']}\n"
            f"Language for all text (title, round titles, questions, answers, notes): {o['language']}\n"
            f"Questions: exactly {o['count']} in total, split over {o['rounds']} round(s) with short round titles.\n"
            f"Kinds of questions: {', '.join(TYPE_WORDS[t] for t in o['types'])}"
            + (" (mix them)." if len(o["types"]) > 1 else " only."))
    return {"model": model, "max_tokens": MAX_TOKENS,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
            "system": SYSTEM,
            "messages": [{"role": "user", "content": user}]}


HTTP_MESSAGES = {
    400: "The request was refused ({kind}).",
    401: "The API key was not accepted. Check it on the host page (AI quiz maker).",
    402: "Your Anthropic account has a billing problem (no credit left?).",
    403: "This API key isn't allowed to do this.",
    404: "Unknown model \"{model}\". Check the model on the host page.",
    413: "The request was too large.",
    429: "Too many requests or a spending limit was reached. Wait a minute and try again.",
}
NO_INTERNET = ("No internet. The box's own Wi-Fi is the game hotspot, so plug a LAN cable with internet into the "
               "box and try again.")


def call_api(body: dict, key: str, opener=None, timeout: float = TIMEOUT_S) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(API_URL, data=data, method="POST", headers={
        "x-api-key": key, "anthropic-version": API_VERSION, "content-type": "application/json"})
    ctx = ssl.create_default_context()
    try:
        if opener:
            resp = opener(req, timeout)
        else:
            resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        with resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        kind = ""
        try:
            kind = (json.loads(e.read().decode("utf-8", "replace")).get("error") or {}).get("type", "")
        except (ValueError, OSError, AttributeError):
            pass
        code = e.code
        if code in HTTP_MESSAGES:
            raise AIError(HTTP_MESSAGES[code].format(kind=kind or code, model=body.get("model")))
        if code >= 500:
            raise AIError("The AI service is busy or has a problem right now. Try again in a few minutes.")
        raise AIError(f"The request was refused ({kind or code}).")
    except ssl.SSLError as e:
        raise AIError(NO_INTERNET + " (Secure connection failed: the box's clock is set once it has internet.)") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if isinstance(getattr(e, "reason", None), ssl.SSLError):
            raise AIError(NO_INTERNET + " (Secure connection failed: the box's clock is set once it has internet.)") from None
        if isinstance(e, TimeoutError) or "timed out" in str(e):
            raise AIError("No answer in time. Try fewer questions, or try again later.") from None
        raise AIError(NO_INTERNET) from None
    except ValueError:
        raise AIError("The answer from the AI service could not be read.") from None


def answer_json(resp: dict) -> dict:
    stop = resp.get("stop_reason")
    if stop == "refusal":
        raise AIError("The AI declined this topic. Try another topic or other wording.")
    if stop == "max_tokens":
        raise AIError("The answer was cut off because it got too long. Ask for fewer questions.")
    if stop != "end_turn":
        raise AIError(f"The answer stopped early ({stop}). Try again.")
    text = next((b.get("text") for b in resp.get("content") or [] if isinstance(b, dict) and b.get("type") == "text"),
                None)
    if not text:
        raise AIError("The answer had no quiz in it. Try again.")
    try:
        data = json.loads(text)
    except ValueError:
        raise AIError("The answer was not in the right format. Try again.") from None
    if not isinstance(data, dict):
        raise AIError("The answer was not in the right format. Try again.")
    return data


def to_quiz(data: dict, fallback_title: str) -> tuple[dict, list[str], list[str], int]:
    """The answer's shape -> our quiz format, checked. Returns (quiz, errors, warnings, media idea count)."""
    rounds, n, ideas = [], 0, 0
    for r in data.get("rounds") or []:
        if not isinstance(r, dict):
            continue
        qs = []
        for a in r.get("questions") or []:
            if not isinstance(a, dict):
                continue
            n += 1
            t = a.get("type") if a.get("type") in TYPES else "buzz"
            notes = str(a.get("notes") or "").strip()
            idea = str(a.get("media_idea") or "").strip()
            if idea:
                ideas += 1
                notes = (notes + "\n" if notes else "") + "Media idea: " + idea
            q = {"id": f"ai{n}", "type": t, "text": str(a.get("text") or "").strip(), "picture": None,
                 "sound": None, "notes": notes, "points": None, "time": None}
            correct = str(a.get("correct") or "").strip()
            if t == "buzz":
                q["answer"] = str(a.get("answer") or "").strip()
            elif t == "choice":
                q["options"] = [str(o).strip() for o in a.get("options") or []]
                q["correct"] = correct.upper()
            else:
                q["correct"] = {"true": True, "false": False}.get(correct.lower(), correct)
            qs.append(q)
        rounds.append({"title": str(r.get("title") or "").strip() or f"Round {len(rounds) + 1}", "questions": qs})
    quiz = {"format": quiz_mod.FORMAT, "title": str(data.get("title") or "").strip() or fallback_title,
            "settings": {}, "rounds": rounds}
    norm, errors, warnings = quiz_mod.normalize(quiz)
    return norm, errors, warnings, ideas


_busy = threading.Lock()


def make(store: KeyStore, opts, opener=None) -> dict:
    """The whole job: check options, call the API, turn the answer into a checked quiz draft."""
    key = store.key()
    if not key:
        raise AIError("No API key on this box yet. Add one on the host page (AI quiz maker).")
    o = check_options(opts)
    if not _busy.acquire(blocking=False):
        raise AIError("A quiz is already being made. Wait for it to finish.")
    try:
        try:
            resp = call_api(build_request(o, store.model()), key, opener)
            data = answer_json(resp)
        except AIError as e:
            raise AIError(store.scrub(str(e))) from None
        quiz, errors, warnings, ideas = to_quiz(data, o["topic"][:60])
        count = sum(len(r["questions"]) for r in quiz.get("rounds", []))
        return {"quiz": quiz, "errors": errors, "warnings": warnings, "count": count, "media_ideas": ideas}
    finally:
        _busy.release()

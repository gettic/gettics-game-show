"""Closest-number questions: the A-D ranges (check, label, make automatically).

A range is {"from": number | null, "to": number | null}, both ends included. Ranges go from low to high and don't
overlap; only the first may have no lower end ("40 or less") and only the last no upper end ("200 or more").
The editor has the same code in JavaScript (web/editor/numranges.js: rangeLabel / makeRanges / parseNumber), keep
them alike (tests/test_ranges_parity.py checks both).
"""
from __future__ import annotations

import math
import re


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


MAX_DECIMALS = 4     # a closest-number answer or range end may have at most this many decimals (see too_precise)


def decimals(v) -> int:
    """How many decimals a number has, from its shortest form (the one Python's repr and JavaScript's String() both
    write, so the hub and the editor agree): 3.5 -> 1, 0.001 -> 3, 1e-05 -> 5, 2399036.63 -> 2."""
    if not is_num(v) or float(v).is_integer():
        return 0
    s = repr(float(v)).lstrip("-")
    mant, _, exp = s.partition("e")
    frac = mant.partition(".")[2]
    return max(0, len(frac) - (int(exp) if exp else 0))


def too_precise(v) -> bool:
    """More decimals than the A-D ranges can use: made ranges step in whole units of the last decimal, so an answer
    like 0.00001 would fall between two ranges. The editor, the spreadsheet import and the hub refuse it."""
    return decimals(v) > MAX_DECIMALS


def too_precise_msg(v) -> str:
    return f"the right number {fmt(v)} has more than {MAX_DECIMALS} decimals (use at most {MAX_DECIMALS})"


def fmt(v) -> str:
    """146 -> "146", 12000 -> "12 000", 3.5 -> "3.5", 1.005 -> "1.005" (the real number, never rounded away)."""
    if float(v).is_integer():
        n = int(v)
        return f"{n:,}".replace(",", " ") if abs(n) >= 10000 else str(n)
    return f"{v:.{decimals(v)}f}"


def label(r: dict) -> str:
    a, b = r.get("from"), r.get("to")
    if a is None:
        return f"{fmt(b)} or less"
    if b is None:
        return f"{fmt(a)} or more"
    return fmt(a) if a == b else f"{fmt(a)} – {fmt(b)}"


def problem(ranges) -> str | None:
    """Why these ranges can't be used, or None."""
    if not isinstance(ranges, list) or not 2 <= len(ranges) <= 4:
        return "fill in 2 to 4 ranges"
    last = len(ranges) - 1
    for i, r in enumerate(ranges):
        if not isinstance(r, dict):
            return "fill in 2 to 4 ranges"
        a, b = r.get("from"), r.get("to")
        if (a is None and i != 0) or (b is None and i != last) or (a is None and b is None):
            return "only the first range may leave \"from\" empty, and only the last \"to\""
        if (a is not None and not is_num(a)) or (b is not None and not is_num(b)):
            return "type only numbers in the ranges"
        if any(x is not None and too_precise(x) for x in (a, b)):
            return f"use at most {MAX_DECIMALS} decimals in the ranges"
        if a is not None and b is not None and a > b:
            return "a range's \"from\" is higher than its \"to\""
        if i and ranges[i - 1].get("to") >= a:
            return "the ranges overlap or aren't lowest first"
    return None


def index_of(ranges: list, value) -> int | None:
    for i, r in enumerate(ranges):
        if (r.get("from") is None or value >= r["from"]) and (r.get("to") is None or value <= r["to"]):
            return i
    return None


def _seed(key: str, count: int) -> int:
    return sum(ord(c) * (i + 1) for i, c in enumerate(str(key))) % count


def _step_units(au: int) -> int:
    """The step in whole units of the last decimal: the largest of 1, 2, 2.5, 5 x 10^k units that is at most a fifth
    of the answer (au = |answer| in units), at least 1 unit; 2.5 x 10^k only when it is a whole number of units.
    Whole numbers only (no powers of ten as floats), so every Python and JavaScript engine picks the same step."""
    best, p = 1, 1
    while 5 * p <= au:
        for c in (p, 2 * p, 5 * p // 2 if p >= 10 else 0, 5 * p):
            if c and 5 * c <= au:
                best = c
        p *= 10
    return best


def make(answer, count: int = 4, key: str = "") -> list[dict]:
    """Even ranges around the answer; the right range's place comes from the key (question id), so the hub and the
    editor preview agree and it isn't always the same letter. The ends are open ("... or less", "... or more").
    The sums are done in whole units of the answer's last decimal, so no rounding error can leave the answer in a
    gap (an answer with more than MAX_DECIMALS decimals is refused before this; it gets ranges for the answer
    rounded to MAX_DECIMALS). Keep it exactly like numranges.js makeRanges (tests/test_ranges_parity.py checks both)."""
    dec = min(decimals(answer), MAX_DECIMALS)
    scale = 10 ** dec
    u = math.floor(answer * scale + 0.5)                 # the answer, in units
    s = _step_units(math.floor(abs(answer) * scale + 0.5))   # the step, in units
    start = (u // s) * s - _seed(key, count) * s
    out = []
    for i in range(count):
        a, b = start + i * s, start + (i + 1) * s - 1
        if dec:
            a, b = a / scale, b / scale
        out.append({"from": None if i == 0 else a, "to": None if i == count - 1 else b})
    return out

_INT3 = re.compile(r"^[0-9]{1,3}([.,][0-9]{3})*$")


def parse_number(text):
    """A number typed by a person (or written by the AI) -> int / float, or None. Spaces and ' between digits are
    ignored ("12 000"). Decimals: "3.5" or "3,5". With both "." and ",", the last one is the decimal mark
    ("1,234.5", "1.234,5"). One mark followed by exactly 3 digits is a thousands mark ("12,000" = "12.000" = 12000,
    but "0,125" = 0.125); the same mark more than once is always a thousands mark. Same as numranges.js parseNumber."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return text if is_num(text) else None
    s = re.sub(r"[\s'’_]", "", str("" if text is None else text).strip())
    if s.startswith("−"):
        s = "-" + s[1:]
    if not re.match(r"^[-+]?[0-9][0-9.,]*$", s):
        return None
    neg = s.startswith("-")
    s = s.lstrip("+-") if s[0] in "+-" else s
    dot, com = s.rfind("."), s.rfind(",")
    if dot >= 0 and com >= 0:
        dec = "." if dot > com else ","
        th = "," if dec == "." else "."
        i = s.rfind(dec)
        whole, frac = s[:i], s[i + 1:]
        if not _INT3.match(whole) or dec in whole or not re.match(r"^[0-9]+$", frac):
            return None
        s = whole.replace(th, "") + "." + frac
    elif dot >= 0 or com >= 0:
        mark = "." if dot >= 0 else ","
        parts = s.split(mark)
        if len(parts) > 2:
            if not re.match(r"^[0-9]{1,3}$", parts[0]) or not all(re.match(r"^[0-9]{3}$", p) for p in parts[1:]):
                return None
            s = "".join(parts)
        elif len(parts[1]) == 3 and re.match(r"^[1-9][0-9]{0,2}$", parts[0]):
            s = "".join(parts)
        elif re.match(r"^[0-9]+$", parts[0]) and re.match(r"^[0-9]+$", parts[1]):
            s = parts[0] + "." + parts[1]
        else:
            return None
    v = float(s)
    if not math.isfinite(v):
        return None
    v = -v if neg else v
    return int(v) if v.is_integer() and abs(v) < 2 ** 53 else v

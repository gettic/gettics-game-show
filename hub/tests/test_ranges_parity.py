"""Closest number: the hub (numranges.py) and the editor (web/editor/numranges.js) must make the same A-D ranges and
read typed numbers the same way, and every set of ranges must be usable (no gaps, no overlaps, the answer inside one
range). Runs the editor's own file in Node; skipped when Node isn't installed (e.g. on the Pi)."""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HUB)

from gsb_hub import numranges  # noqa: E402

JS_FILE = os.path.join(HUB, "web", "editor", "numranges.js")
TYPED = ["12 000", "12,000", "12.000", "3,5", "3.5", "0,125", "1,234.5", "1.234,5", "1.000.000", "1,000,000", "-17",
         "−4,25", "+8", "1969", " 146 ", "12'000", "1 234 567,89", "abc", "5.", ".5", "1,2.5", "1.2.3", "12,00,000",
         "", "1e5", "0", "-0,5", "99.99", "1234,567", "12 000,5", "7 1/2"]


def _answers():
    rnd = random.Random(7)
    out = [0, 1, 2, 3, 5, 7, 9, 10, 12, 13, 16, 17, 18, 22, 24, 0.5, 1.3, 1.5, 1.7, 2.2, 2.25, 0.13, 0.22, 3.14,
           146, 999, 1000, 12345, 1969, 0.05, -5, -17, -146, 37.5, 99.99, 250000]
    out += list(range(-30, 400))
    out += [round(x * 0.1, 1) for x in range(0, 300)] + [round(x * 0.01, 2) for x in range(0, 300)]
    out += [round(rnd.uniform(-1e4, 1e7), rnd.choice([0, 1, 2])) for _ in range(1500)]
    # 3 and 4 decimals (they used to get whole-number ranges with a gap at the answer)
    out += [0.001, 1.005, 2.675, 12.345, 0.0001, 9.9999, -0.003, 0.6, 0.3, 1.0005, 1234.5678, 0.0625]
    # once picked another step in Node on Linux (Math.pow(10, -4) one bit off): the step must come from whole units
    out += [49387.4216, -49387.4216, 24999.9999, 25000.0001, 12500.0005, 99999.9999, 5000.0001, 0.0005, 0.0012]
    out += [round(x * 0.001, 3) for x in range(0, 300)] + [round(x * 0.0001, 4) for x in range(0, 300)]
    out += [round(rnd.uniform(-100, 1e5), rnd.choice([3, 4])) for _ in range(800)]
    return out


# formatting / too-many-decimals: the hub and the editor must say the same (more than 4 decimals = refused)
FMT = [0, 1.5, 0.001, 1.005, 2.675, 12.345, 0.0001, 0.00001, 3.14159, 123.45678, -0.003, 12000, 0.1 + 0.2, 99.99,
       1e-7, 1234.5678, 0.12345]


def run_node(code: str) -> str:
    """Run numranges.js + code in Node; returns stdout."""
    with open(JS_FILE, encoding="utf-8") as f:
        src = f.read()
    d = tempfile.mkdtemp(prefix="gsb_ranges_parity_")
    try:
        p = os.path.join(d, "ranges.js")
        with open(p, "w", encoding="utf-8") as f:
            f.write(src + "\nconst R = globalThis.GSBRanges;\n" + code)
        run = subprocess.run(["node", p], capture_output=True, text=True, encoding="utf-8", timeout=120)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if run.returncode != 0:
        raise AssertionError(run.stderr)
    return run.stdout


class RangeTest(unittest.TestCase):
    KEYS = ("n1", "x7", "", "question_12")

    def test_hub_ranges_are_always_usable(self):
        for v in _answers():
            for k in self.KEYS:
                rs = numranges.make(v, 4, k)
                self.assertIsNone(numranges.problem(rs), (v, k, rs))
                self.assertIsNotNone(numranges.index_of(rs, v), (v, k, rs))

    def test_more_than_two_decimals(self):
        from gsb_hub import quiz as quiz_mod
        # the probe cases from the pre-release test: the made ranges hold the answer and the hub accepts them
        for ans in (0.001, 1.005, 2.675, 12.345):
            rs = numranges.make(ans, 4, "zz9")
            self.assertIsNone(numranges.problem(rs), (ans, rs))
            self.assertIsNotNone(numranges.index_of(rs, ans), (ans, rs))
            q = {"format": 1, "title": "x", "rounds": [{"title": "R", "questions": [
                {"id": "zz9", "type": "number", "text": "n?", "answer": ans, "ranges": rs}]}]}
            self.assertEqual(quiz_mod.normalize(q)[1], [])
        self.assertEqual([numranges.fmt(v) for v in (1.005, 0.001, 2.675, 0.3)], ["1.005", "0.001", "2.675", "0.3"])
        # more than 4 decimals: refused by the hub, with the real number in the message
        self.assertTrue(numranges.too_precise(0.00001) and numranges.too_precise(3.14159))
        self.assertFalse(numranges.too_precise(1234.5678) or numranges.too_precise(0.3))
        q = {"format": 1, "title": "x", "settings": {"number_auto_ranges": True}, "rounds": [{"title": "R", "questions": [
            {"id": "a", "type": "number", "text": "n?", "answer": 3.14159}]}]}
        self.assertEqual(quiz_mod.normalize(q)[1],
                         ["Round 1, question 1: the right number 3.14159 has more than 4 decimals (use at most 4)"])
        self.assertEqual(numranges.problem([{"from": None, "to": 0.12345}, {"from": 0.2, "to": None}]),
                         "use at most 4 decimals in the ranges")

    def test_the_old_bad_cases(self):
        self.assertEqual([numranges.label(r) for r in numranges.make(17, 4, "n1")],
                         ["17 or less", "18 – 19", "20 – 21", "22 or more"])
        # step 5000 (the largest 1/2/2.5/5 x 10^k at most a fifth of the answer), on every platform (CI run 49105046436
        # got step 2000 in the editor on Linux)
        self.assertEqual([numranges.label(r) for r in numranges.make(49387.4216, 4, "n1")],
                         ["49999.9999 or less", "50 000 – 54999.9999", "55 000 – 59999.9999", "60 000 or more"])
        self.assertEqual([numranges._step_units(au) for au in (0, 4, 5, 9, 10, 49, 50, 124, 125, 249, 250, 493874216)],
                         [1, 1, 1, 1, 2, 5, 10, 20, 25, 25, 50, 50000000])

    def test_typed_numbers(self):
        p = numranges.parse_number
        self.assertEqual([p(x) for x in ("12 000", "12,000", "12.000", "3,5", "0,125", "1,234.5", "1.234,5", "-17")],
                         [12000, 12000, 12000, 3.5, 0.125, 1234.5, 1234.5, -17])
        self.assertIsInstance(p("12 000"), int)
        for bad in ("abc", "", None, True, "5.", "1,2.5", "1.2.3", "1e5", float("nan")):
            self.assertIsNone(p(bad), bad)

    @unittest.skipUnless(shutil.which("node"), "needs Node.js (PC)")
    def test_hub_and_editor_make_the_same_ranges(self):
        cases = [[v, k] for v in _answers() for k in self.KEYS]
        out = json.loads(run_node("const cases = " + json.dumps(cases) + ";\n"
                                  "console.log(JSON.stringify(cases.map(([v, k]) => { const r = R.makeRanges(v, 4, k);"
                                  " return [r, r.map(R.rangeLabel), R.rangeProblem(r)]; })));\n"))
        diff = []
        for (v, k), (jr, jl, jp) in zip(cases, out):
            pr = numranges.make(v, 4, k)
            if json.loads(json.dumps(pr)) != jr or [numranges.label(r) for r in pr] != jl or jp is not None:
                diff.append((v, k, pr, jr))
        self.assertEqual(diff[:5], [], f"{len(diff)} of {len(cases)} differ")

    @unittest.skipUnless(shutil.which("node"), "needs Node.js (PC)")
    def test_hub_and_editor_format_numbers_the_same(self):
        out = json.loads(run_node("console.log(JSON.stringify(" + json.dumps(FMT) + ".map(v => [R.fmtNum(v), R.decimals(v),"
                                  " R.tooPrecise(v), R.tooPrecise(v) ? R.tooPreciseMsg(v) : null])));\n"))
        self.assertEqual(out, [[numranges.fmt(v), numranges.decimals(v), numranges.too_precise(v),
                                numranges.too_precise_msg(v) if numranges.too_precise(v) else None] for v in FMT])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js (PC)")
    def test_hub_and_editor_read_typed_numbers_the_same(self):
        out = json.loads(run_node("console.log(JSON.stringify(" + json.dumps(TYPED) + ".map(R.parseNumber)));\n"))
        self.assertEqual(out, [numranges.parse_number(t) for t in TYPED])


if __name__ == "__main__":
    unittest.main()
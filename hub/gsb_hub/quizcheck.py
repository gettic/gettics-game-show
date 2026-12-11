"""Check quiz files without starting the hub (for people who write or receive quiz files).

  python -m gsb_hub.quizcheck <quiz folder | quiz.json | quiz .zip> [more ...] [--json]

Same checks as the hub and the editor: errors make a quiz unplayable, warnings (like a missing picture file) don't.
Exit code 0 = every quiz is playable, 1 = at least one has errors, 2 = bad usage.
"""
from __future__ import annotations

import io
import json
import os
import sys
import zipfile

from . import quiz as quiz_mod
from . import quizstore


def _from_zip(path: str) -> tuple[dict | None, list[str], list[str]]:
    try:
        z = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile):
        return None, [], ["this is not a .zip file"]
    with z:
        names = [n.replace("\\", "/") for n in z.namelist()]
        top = [n for n in names if n.endswith("quiz.json") and n.count("/") <= 1]
        if not top:
            return None, [], ["no quiz.json in the zip"]
        prefix = top[0][:-len("quiz.json")]
        try:
            data = json.load(io.TextIOWrapper(z.open(top[0]), encoding="utf-8-sig"))
        except (ValueError, KeyError) as e:
            return None, [], [f"cannot read quiz.json: {e}"]
        media = sorted(n[len(prefix):] for n in names if n.startswith(prefix + "media/") and not n.endswith("/"))
        return data, media, []


def check(path: str) -> dict:
    """{"path", "title", "questions", "errors", "warnings"} for one quiz."""
    data, media, errors = None, [], []
    if os.path.isdir(path):
        jpath = os.path.join(path, "quiz.json")
        media = quizstore.media_files(path)
    elif path.lower().endswith(".zip"):
        data, media, errors = _from_zip(path)
        jpath = None
    else:
        jpath = path
        folder = os.path.dirname(os.path.abspath(path))
        media = quizstore.media_files(folder)
    if jpath is not None:
        try:
            with open(jpath, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except FileNotFoundError:
            errors = [f"not found: {jpath}"]
        except (OSError, ValueError) as e:
            errors = [f"cannot read {jpath}: {e}"]
    if data is None:
        return {"path": path, "title": None, "questions": 0, "errors": errors, "warnings": []}
    norm, errors, warnings = quiz_mod.normalize(data)
    warnings = warnings + quizstore.missing_media(norm, media)
    count = sum(len(r.get("questions") or []) for r in norm.get("rounds") or [])
    return {"path": path, "title": norm.get("title"), "questions": count, "errors": errors, "warnings": warnings}


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in args
    paths = [a for a in args if a != "--json"]
    if not paths or any(p in ("-h", "--help") for p in paths):
        print(__doc__.strip())
        return 2
    results = [check(p) for p in paths]
    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=1))
    else:
        for r in results:
            state = "PROBLEMS" if r["errors"] else "OK"
            print(f"{state}  {r['path']}: {r['title'] or '?'} ({r['questions']} questions)")
            for e in r["errors"]:
                print(f"  error:   {e}")
            for w in r["warnings"]:
                print(f"  warning: {w}")
    return 1 if any(r["errors"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())

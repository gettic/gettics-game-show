"""Make the editor's ready-made files (run again after changing settings.py, a quiz template or a theme):

  web/editor/data.js                     settings table + quiz templates + theme answer colors + the AI
                                         instruction's parts, so the editor also works when opened from a folder
                                         on a PC (no server to ask)
  web/editor/template-media/<id>.js      a template's own pictures / sounds as data: URLs; the editor loads it
                                         only when that template is picked (a <script>, which also works from a
                                         folder on a PC, where fetch() can't read files)
  web/editor/files/quiz-template.xlsx    spreadsheet template (one example row per question type) + a Help sheet
  web/editor/files/quiz-template.csv     the same rows as CSV (";" and UTF-8 with BOM, so Excel opens it right)

  python tools/make_editor_files.py           write the files
  python tools/make_editor_files.py --check   exit 1 if a file is out of date (the tests do this)

Standard library only; the .xlsx is a zip of XML files with fixed dates, so the output is always identical.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import sys
import zipfile
from xml.sax.saxutils import escape

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HUB)

from gsb_hub import aiquiz  # noqa: E402
from gsb_hub import quiz as quiz_mod  # noqa: E402
from gsb_hub import settings as settings_mod  # noqa: E402
from gsb_hub.engine import PALETTE  # noqa: E402

EDITOR = os.path.join(HUB, "web", "editor")
COLUMNS = ["round", "round kind", "type", "question", "answer", "A", "B", "C", "D", "correct", "points", "time",
           "picture", "sound", "category", "notes"]


def row(rnd, kind, qtype, question, answer="", opts=("", "", "", ""), correct="", points="", time="", picture="",
        sound="", category="", notes="") -> list[str]:
    """One spreadsheet row in COLUMNS order."""
    return [rnd, kind, qtype, question, answer, *opts, correct, points, time, picture, sound, category, notes]


EXAMPLES = [
    row("Round 1", "", "buzz", "Which planet in our solar system has the most moons?", "Saturn",
        notes="About 270 moons, and more keep being found"),
    row("Round 1", "", "choice", "Which of these animals can sleep standing up?",
        opts=("Horse", "Cat", "Rabbit", "Dolphin"), correct="A", time="20"),
    row("Round 1", "", "truefalse", "A group of flamingos is called a flamboyance.", correct="true"),
    row("Round 2", "", "picture", "Which city is this?", "Paris", picture="paris.jpg",
        notes="Add the picture paris.jpg in the editor after the import"),
    row("Round 2", "", "sound", "Name this song!", "Happy Birthday", points="500", sound="song.mp3",
        notes="Add the sound song.mp3 in the editor after the import"),
    row("Round 2", "", "picture reveal", "What is in the picture?", "A lighthouse", picture="lighthouse.jpg",
        notes="The picture starts blurry and gets clearer. Add lighthouse.jpg in the editor after the import"),
    row("Round 3", "", "number", "In which year did the first person walk on the Moon?", "1969",
        opts=("1959 or less", "1960-1969", "1970-1979", "1980 or more"),
        notes="Closest number: A-D are ranges, lowest first, like: 40 or less, 41-199, 200 or more (or one number)"),
    row("Round 3", "", "number", "How many bones are in the adult human body?", "206",
        notes="A-D left empty: 4 ranges are made around the answer"),
    row("Speed round", "speed", "truefalse", "The Sun is a star.", correct="true",
        notes="The first round kind filled in sets the kind of the whole round"),
    row("Speed round", "", "buzz", "What is the capital of Italy?", "Rome"),
    row("Final", "wager", "choice", "Which is the smallest country in the world?",
        opts=("Monaco", "Vatican City", "San Marino", "Liechtenstein"), correct="B", category="Geography",
        notes="Final wager: the players bet points after seeing the category"),
]
# the AI instruction's example rows (data.js): one normal row per type; one row to show a special round (its round
# name and kind are filled in by ai.js); the final wager row by the type it gets (see aiquiz.wager_types)
AI_EXAMPLES = {
    "buzz": row("Round 1", "normal", "buzz", "Which planet in our solar system has the most moons?", "Saturn",
                notes="About 270 moons, and more keep being found"),
    "choice": row("Round 1", "normal", "choice", "Which of these animals can sleep standing up?",
                  opts=("Horse", "Cat", "Rabbit", "Dolphin"), correct="A"),
    "truefalse": row("Round 1", "normal", "truefalse", "A group of flamingos is called a flamboyance.",
                     correct="true"),
    "number": row("Round 1", "normal", "number", "How many bones are in the adult human body?", "206"),
}
AI_SPECIAL_EXAMPLES = {
    "buzz": row("", "", "buzz", "What is the capital of Italy?", "Rome"),
    "choice": row("", "", "choice", "How many sides does a hexagon have?", opts=("5", "6", "7", "8"), correct="B"),
    "truefalse": row("", "", "truefalse", "The Sun is a star.", correct="true"),
    "number": row("", "", "number", "How many keys does a standard piano have?", "88"),
}
AI_WAGER_EXAMPLES = {
    "choice": row("Final wager", "wager", "choice", "Which is the smallest country in the world?",
                  opts=("Monaco", "Vatican City", "San Marino", "Liechtenstein"), correct="B", category="Geography"),
    "truefalse": row("Final wager", "wager", "truefalse", "Mount Everest is the highest mountain above sea level.",
                     correct="true", category="Geography"),
    "number": row("Final wager", "wager", "number", "In which year did the Titanic sink?", "1912",
                  category="History"),
}
HELP = [
    ["Column", "What to write"],
    ["round", "Round name. Rows next to each other with the same round name become one round (an empty cell = "
              "the round above)."],
    ["round kind", "Empty or normal = a normal round. Special rounds: speed (speed round), elimination (last one "
                   "standing), lightning (lightning bonus: one player or team answers) or wager (final wager). The "
                   "first filled cell of a round sets its kind; change its rules in the editor (the round's panel)."],
    ["type", "buzz = players buzz in and answer out loud; choice = multiple choice A-D; truefalse = true or false; "
             "number = closest number (players pick the range A-D the right number is in); picture reveal = a "
             "picture that starts blurry and gets clearer (buzz in); picture / sound = a picture or sound question "
             "(buzz in, or A-D if you fill in A and B)."],
    ["question", "The question shown on the big screen."],
    ["answer", "buzz / picture / sound / picture reveal: the answer (only the host sees it until it is revealed). "
               "number: the right number (at most 4 decimals). 3.5 and 3,5 both work; 12 000, 12,000 and 12.000 "
               "all mean twelve thousand."],
    ["A, B, C, D", "choice: the answers (2 to 4). For fewer answers, leave D (or C and D) empty. number: the ranges, "
                   "lowest first, like: 40 or less, 41-199, 200 or more (or one number). Leave A-D empty to make 4 "
                   "ranges around the answer."],
    ["correct", "choice: the right letter (A-D). truefalse: true or false (also yes/no, ja/nej, sand/falsk). "
                "number: leave empty."],
    ["points", "Leave empty to use the quiz setting."],
    ["time", "Seconds to answer. Leave empty to use the quiz setting."],
    ["picture, sound", "File name only. Add the file itself in the editor after the import. A picture reveal "
                       "needs a picture."],
    ["category", "Final wager: a short category shown while the players bet (empty = the round's name)."],
    ["notes", "Only the host sees these."],
    ["", "Save it as CSV: File > Download > CSV (Google Sheets) or Save as > CSV (Excel). Then: quiz "
         "editor > Import spreadsheet."],
]
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp",
        ".svg": "image/svg+xml", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav", ".m4a": "audio/mp4"}
STAMP = (2026, 1, 1, 0, 0, 0)


def template_media(folder: str, quiz: dict) -> dict:
    """The template's own pictures / sounds that its questions use, as data: URLs (the editor also works from a folder
    on a PC, where it can't fetch files)."""
    out = {}
    for r in quiz.get("rounds", []):
        for q in r.get("questions", []):
            for m in ("picture", "sound"):
                path = q.get(m)
                if not path or path in out:
                    continue
                fp = os.path.join(folder, *path.split("/"))
                ext = os.path.splitext(fp)[1].lower()
                if not os.path.isfile(fp) or ext not in MIME:
                    raise SystemExit(f"template {os.path.basename(folder)}: {path} is missing or not a picture/sound")
                with open(fp, "rb") as f:
                    out[path] = f"data:{MIME[ext]};base64," + base64.b64encode(f.read()).decode("ascii")
    return out


def media_js(tid: str, media: dict) -> bytes:
    """template-media/<id>.js: one line, no line break at the end (so git's line endings can't change its bytes)."""
    return ("/* Made by tools/make_editor_files.py - don't edit by hand. */ "
            "(window.GSB_TEMPLATE_MEDIA = window.GSB_TEMPLATE_MEDIA || {})[" + json.dumps(tid) + "] = "
            + json.dumps(media, ensure_ascii=False, separators=(",", ":")) + ";").encode("utf-8")


def templates_media() -> dict:
    """{template id: its media} for the templates that use pictures / sounds."""
    out = {}
    tdir = os.path.join(HUB, "quiz-templates")
    for name in sorted(os.listdir(tdir)):
        q = quiz_mod.load(os.path.join(tdir, name))
        media = template_media(os.path.join(tdir, name), {k: v for k, v in q.items() if not k.startswith("_")})
        if media:
            out[name] = media
    return out


def data_js() -> bytes:
    templates = []
    with_media = templates_media()
    tdir = os.path.join(HUB, "quiz-templates")
    for name in sorted(os.listdir(tdir)):
        q = quiz_mod.load(os.path.join(tdir, name))
        clean = {k: v for k, v in q.items() if not k.startswith("_")}
        entry = {"id": name, "title": q["title"], "description": q.get("description", ""), "quiz": clean}
        if name in with_media:           # the editor loads this file when the template is picked, then copies them
            entry["media_js"] = f"template-media/{name}.js"
        templates.append(entry)
    themes = {}
    troot = os.path.join(HUB, "web", "themes")
    for name in sorted(os.listdir(troot), key=lambda n: (n != "pixel", n)):    # the default first
        p = os.path.join(troot, name, "theme.json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                t = json.load(f)
            themes[name] = {"name": t.get("name", name), "answers": t.get("answers", {})}
    data = {"settings": settings_mod.table(), "templates": templates, "themes": themes,
            "palette": [{"name": n, "color": c} for n, c in PALETTE],
            "columns": COLUMNS, "picture_ext": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"],
            "sound_ext": [".mp3", ".ogg", ".wav", ".m4a"],
            # the optional "Make a quiz with AI" view: the copy-paste instruction uses the template's own rows
            "ai": {"examples": AI_EXAMPLES, "special_examples": AI_SPECIAL_EXAMPLES,
                   "wager_examples": AI_WAGER_EXAMPLES,
                   "levels": [{"id": lv["id"], "label": lv["label"], "prompt": lv["prompt"]} for lv in aiquiz.LEVELS],
                   "specials": [{k: sp[k] for k in ("id", "label", "count", "title", "prompt")}
                                for sp in aiquiz.SPECIALS],
                   "default_types": list(aiquiz.DEFAULT_TYPES), "ad_types": list(aiquiz.AD_TYPES),
                   "languages": aiquiz.LANGUAGES, "rules": aiquiz.QUALITY_RULES,
                   "max_questions": aiquiz.MAX_QUESTIONS, "max_rounds": aiquiz.MAX_ROUNDS}}
    text = ("/* Made by tools/make_editor_files.py - don't edit by hand. */\n"
            "window.GSB_EDITOR_DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n")
    return text.encode("utf-8")


def csv_bytes() -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(COLUMNS)
    w.writerows(EXAMPLES)
    return ("﻿" + buf.getvalue()).encode("utf-8")


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet(rows, widths) -> str:
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    out = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, v in enumerate(row):
            if v == "":
                continue
            style = ' s="1"' if r == 1 else ' s="2"'
            cells.append(f'<c r="{_col(c)}{r}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(v)}</t></is></c>')
        out.append(f'<row r="{r}">{"".join(cells)}</row>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
            'state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(out)}</sheetData></worksheet>')


def xlsx_bytes() -> bytes:
    files = {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>',
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Questions" sheetId="1" r:id="rId1"/><sheet name="Help" sheetId="2" r:id="rId2"/></sheets>'
            '</workbook>',
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '</Relationships>',
        "xl/styles.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
            '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FFC8102E"/><bgColor indexed="64"/></patternFill></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
            '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1">'
            '<alignment wrapText="1" vertical="top"/></xf></cellXfs>'
            '</styleSheet>',
        "xl/worksheets/sheet1.xml": _sheet([COLUMNS] + EXAMPLES,
                                           [12, 11, 13, 50, 20, 14, 14, 14, 14, 9, 8, 7, 14, 14, 14, 40]),
        "xl/worksheets/sheet2.xml": _sheet(HELP, [16, 110]),
    }
    buf = io.BytesIO()
    # stored, not deflated: the same bytes on every system (zlib versions compress differently); it's small anyway
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for name, text in files.items():
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3            # zipfile writes the current OS here; fix it so every system matches
            info.external_attr = 0o644 << 16
            z.writestr(info, text.encode("utf-8"))
    return buf.getvalue()


MEDIA_DIR = os.path.join(EDITOR, "template-media")


def build() -> dict:
    out = {os.path.join(EDITOR, "data.js"): data_js(),
           os.path.join(EDITOR, "files", "quiz-template.csv"): csv_bytes(),
           os.path.join(EDITOR, "files", "quiz-template.xlsx"): xlsx_bytes()}
    for tid, media in templates_media().items():
        out[os.path.join(MEDIA_DIR, tid + ".js")] = media_js(tid, media)
    return out


def stale_media(made: dict) -> list[str]:
    """template-media files no template makes any more (a template was removed or lost its pictures)."""
    if not os.path.isdir(MEDIA_DIR):
        return []
    return [os.path.join(MEDIA_DIR, n) for n in sorted(os.listdir(MEDIA_DIR)) if os.path.join(MEDIA_DIR, n) not in made]


def out_of_date() -> list[str]:
    made = build()
    bad = stale_media(made)
    for path, data in made.items():
        try:
            with open(path, "rb") as f:
                if f.read() == data:
                    continue
        except OSError:
            pass
        bad.append(path)
    return bad


def main() -> int:
    if "--check" in sys.argv:
        bad = out_of_date()
        for p in bad:
            print("out of date:", p)
        return 1 if bad else 0
    for path, data in build().items():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        print("wrote", path)
    for p in stale_media(build()):
        print("not made by any template any more (remove it by hand):", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Make the editor's ready-made files (run again after changing settings.py, a quiz template or a theme):

  web/editor/data.js                     settings table + quiz templates + theme answer colors, so the editor
                                         also works when opened from a folder on a PC (no server to ask)
  web/editor/files/quiz-template.xlsx    spreadsheet template (one example row per question type) + a Help sheet
  web/editor/files/quiz-template.csv     the same rows as CSV (";" and UTF-8 with BOM, so Excel opens it right)

  python tools/make_editor_files.py           write the files
  python tools/make_editor_files.py --check   exit 1 if a file is out of date (the tests do this)

Standard library only; the .xlsx is a zip of XML files with fixed dates, so the output is always identical.
"""
from __future__ import annotations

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
COLUMNS = ["round", "type", "question", "answer", "A", "B", "C", "D", "correct", "points", "time", "picture",
           "sound", "notes"]
EXAMPLES = [
    ["Round 1", "buzz", "Which planet in our solar system has the most moons?", "Saturn", "", "", "", "", "", "", "",
     "", "", "Also accept: the ringed planet"],
    ["Round 1", "choice", "Which of these animals can sleep standing up?", "", "Horse", "Cat", "Rabbit", "Dolphin",
     "A", "", "20", "", "", ""],
    ["Round 1", "truefalse", "A group of flamingos is called a flamboyance.", "", "", "", "", "", "true", "", "", "",
     "", ""],
    ["Round 2", "picture", "Which city is this?", "Paris", "", "", "", "", "", "", "", "paris.jpg", "",
     "Add the picture paris.jpg in the editor after the import"],
    ["Round 2", "sound", "Name this song!", "Happy Birthday", "", "", "", "", "", "500", "", "", "song.mp3",
     "Add the sound song.mp3 in the editor after the import"],
]
HELP = [
    ["Column", "What to write"],
    ["round", "Round name. Rows with the same round name in a row become one round."],
    ["type", "buzz = players buzz in and answer out loud; choice = multiple choice A-D; truefalse = true or false; "
             "picture / sound = a picture or sound question (buzz in, or A-D if you fill in A and B)."],
    ["question", "The question shown on the big screen."],
    ["answer", "buzz / picture / sound: the answer (only the host sees it until it is revealed)."],
    ["A, B, C, D", "choice: the answers (2 to 4). Leave C and D empty for 2 or 3 answers."],
    ["correct", "choice: the right letter (A-D). truefalse: true or false (also yes/no, ja/nej, sand/falsk)."],
    ["points", "Leave empty to use the quiz setting."],
    ["time", "Seconds to answer. Leave empty to use the quiz setting."],
    ["picture, sound", "File name only. Add the file itself in the editor after the import."],
    ["notes", "Only the host sees these."],
    ["", "Save as CSV or keep it as .xlsx and use File > Download > CSV (Google Sheets) / Save as > CSV (Excel). "
         "Then: quiz editor > Import spreadsheet."],
]
STAMP = (2026, 1, 1, 0, 0, 0)


def data_js() -> bytes:
    templates = []
    tdir = os.path.join(HUB, "quiz-templates")
    for name in sorted(os.listdir(tdir)):
        q = quiz_mod.load(os.path.join(tdir, name))
        clean = {k: v for k, v in q.items() if not k.startswith("_")}
        templates.append({"id": name, "title": q["title"], "description": q.get("description", ""), "quiz": clean})
    themes = {}
    troot = os.path.join(HUB, "web", "themes")
    for name in sorted(os.listdir(troot), key=lambda n: (n != "primetime", n)):    # the default first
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
            "ai": {"examples": EXAMPLES[:3], "levels": [{"id": lv["id"], "label": lv["label"], "prompt": lv["prompt"]}
                                                        for lv in aiquiz.LEVELS],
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
                                           [12, 11, 50, 20, 14, 14, 14, 14, 9, 8, 7, 14, 14, 40]),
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


def build() -> dict:
    return {os.path.join(EDITOR, "data.js"): data_js(),
            os.path.join(EDITOR, "files", "quiz-template.csv"): csv_bytes(),
            os.path.join(EDITOR, "files", "quiz-template.xlsx"): xlsx_bytes()}


def out_of_date() -> list[str]:
    bad = []
    for path, data in build().items():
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
    return 0


if __name__ == "__main__":
    sys.exit(main())

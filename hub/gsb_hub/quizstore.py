"""Quiz files for the editor: read/save, pictures and sounds, delete (to a trash folder), .zip export/import.

A quiz .zip has the same layout as a quiz folder: quiz.json + media/<files> (a single top folder is accepted too,
since Windows "Send to > Compressed folder" adds one). Import is careful: only quiz.json and media files with known
extensions, no paths outside the folder, size and file-count limits, quiz.json must pass the quiz checks.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import time
import unicodedata
import zipfile

from . import quiz as quiz_mod

PICTURE_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg")
SOUND_EXT = (".mp3", ".ogg", ".wav", ".m4a")
MEDIA_EXT = PICTURE_EXT + SOUND_EXT
MAX_MEDIA = 20 * 1024 * 1024          # one picture or sound
MAX_ZIP = 300 * 1024 * 1024           # a whole quiz, unpacked
MAX_FILES = 1000


class StoreError(Exception):
    pass


def _folder(root: str, qid: str) -> str:
    if not quiz_mod.valid_id(qid):
        raise StoreError("That quiz can't be found.")
    return os.path.join(root, qid)


_TRANSLIT = str.maketrans({"æ": "ae", "Æ": "Ae", "ø": "oe", "Ø": "Oe", "å": "aa", "Å": "Aa", "ß": "ss"})


def slug(title: str) -> str:
    t = str(title or "").translate(_TRANSLIT)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:40]
    return t or "quiz"


def new_id(root: str, title: str) -> str:
    base = slug(title)
    qid, n = base, 2
    while os.path.exists(os.path.join(root, qid)):
        qid = f"{base}-{n}"
        n += 1
    return qid


def media_files(folder: str) -> list[str]:
    out = []
    mdir = os.path.join(folder, "media")
    for dirpath, _, files in os.walk(mdir):
        for f in files:
            if f.lower().endswith(MEDIA_EXT):
                rel = os.path.relpath(os.path.join(dirpath, f), folder).replace(os.sep, "/")
                out.append(rel)
    return sorted(out)


def read(root: str, qid: str) -> dict:
    """The quiz as stored (even with problems, so the editor can fix it) + its problems and media files."""
    folder = _folder(root, qid)
    try:
        with open(os.path.join(folder, "quiz.json"), "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise StoreError("quiz not found")
    except (OSError, ValueError) as e:
        raise StoreError(f"cannot read quiz.json: {e}")
    norm, errors, warnings = quiz_mod.normalize(data)
    media = media_files(folder)
    warnings += missing_media(norm, media)
    return {"id": qid, "quiz": data, "errors": errors, "warnings": warnings, "media": media}


def missing_media(quiz: dict, media: list[str]) -> list[str]:
    have = set(media)
    out = []
    for ri, r in enumerate(quiz.get("rounds") or []):
        for qi, q in enumerate(r.get("questions") or []):
            for m in ("picture", "sound"):
                p = q.get(m)
                if isinstance(p, str) and p and p.replace("\\", "/") not in have:
                    out.append(f"Round {ri + 1}, question {qi + 1}: {m} file {p} is missing - add it in the editor")
    return out


def save(root: str, qid: str | None, data, is_loaded=None) -> dict:
    """Save a quiz from the editor. Saved even with problems (work in progress); problems are returned and the
    host page won't load the quiz until they are fixed. qid None = new quiz (id made from the title)."""
    if not isinstance(data, dict) or not isinstance(data.get("rounds"), list):
        raise StoreError("not a quiz")
    data = {k: v for k, v in data.items() if not k.startswith("_")}
    norm, errors, warnings = quiz_mod.normalize(data)
    if qid is None:
        qid = new_id(root, data.get("title"))
    folder = _folder(root, qid)
    data["title"] = norm.get("title", "Untitled quiz")
    quiz_mod.save(folder, data)
    media = media_files(folder)
    warnings += missing_media(norm, media)
    return {"id": qid, "errors": errors, "warnings": warnings, "media": media}


def safe_name(name: str) -> str:
    base = os.path.basename(str(name or "").replace("\\", "/"))
    stem, ext = os.path.splitext(base)
    ext = ext.lower()
    if ext not in MEDIA_EXT:
        raise StoreError(f"only pictures ({', '.join(PICTURE_EXT)}) and sounds ({', '.join(SOUND_EXT)})")
    stem = unicodedata.normalize("NFKD", stem.translate(_TRANSLIT)).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-")[:60] or "file"
    return stem + ext


def save_media(root: str, qid: str, name: str, body: bytes) -> str:
    """Store one picture/sound in the quiz's media folder. Returns its path inside the quiz ('media/x.jpg')."""
    folder = _folder(root, qid)
    if not os.path.isfile(os.path.join(folder, "quiz.json")):
        raise StoreError("save the quiz first")
    if len(body) > MAX_MEDIA:
        raise StoreError(f"file too large (max {MAX_MEDIA // (1024 * 1024)} MB)")
    if not body:
        raise StoreError("empty file")
    fname = safe_name(name)
    mdir = os.path.join(folder, "media")
    os.makedirs(mdir, exist_ok=True)
    stem, ext = os.path.splitext(fname)
    n = 2
    while os.path.exists(os.path.join(mdir, fname)):
        with open(os.path.join(mdir, fname), "rb") as f:
            if f.read() == body:            # same file uploaded again: reuse it
                return "media/" + fname
        fname = f"{stem}-{n}{ext}"
        n += 1
    tmp = os.path.join(mdir, ".up-" + fname)
    with open(tmp, "wb") as f:
        f.write(body)
    os.replace(tmp, os.path.join(mdir, fname))
    return "media/" + fname


def delete(root: str, trash: str, qid: str) -> str:
    """Move a quiz folder to the trash folder (nothing is really deleted)."""
    folder = _folder(root, qid)
    if not os.path.isdir(folder):
        raise StoreError("quiz not found")
    os.makedirs(trash, exist_ok=True)
    dest = os.path.join(trash, f"{qid}-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.move(folder, dest)
    return dest


def export_zip(root: str, qid: str) -> bytes:
    folder = _folder(root, qid)
    if not os.path.isfile(os.path.join(folder, "quiz.json")):
        raise StoreError("quiz not found")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(folder, "quiz.json"), "quiz.json")
        for rel in media_files(folder):
            # pictures and sounds are compressed already
            z.write(os.path.join(folder, *rel.split("/")), rel, compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


def _member_path(name: str, prefix: str) -> str | None:
    """Path inside the quiz for a zip member, or None to skip it (folders, __MACOSX, Thumbs.db ...)."""
    n = name.replace("\\", "/")
    if not n.startswith(prefix):
        return None
    rel = n[len(prefix):]
    if not rel or rel.endswith("/"):
        return None
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts) or ":" in rel or rel.startswith("/"):
        raise StoreError(f"unsafe path in the zip: {name}")
    if rel == "quiz.json":
        return rel
    if parts[0] == "media" and len(parts) >= 2 and rel.lower().endswith(MEDIA_EXT) and not parts[-1].startswith("."):
        return rel
    return None


def import_zip(root: str, body: bytes) -> dict:
    """Unpack a quiz .zip into a new quiz folder. Returns {"id", "title", "warnings", "skipped"}."""
    try:
        z = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        raise StoreError("this is not a .zip file")
    with z:
        infos = z.infolist()
        if len(infos) > MAX_FILES:
            raise StoreError(f"too many files in the zip (max {MAX_FILES})")
        names = [i.filename.replace("\\", "/") for i in infos]
        if "quiz.json" in names:
            prefix = ""
        else:
            tops = [n for n in names if n.endswith("/quiz.json") and n.count("/") == 1 and not n.startswith("__MACOSX")]
            if len(tops) != 1:
                raise StoreError("This .zip has no quiz in it. Use one saved from the quiz editor.")
            prefix = tops[0][: -len("quiz.json")]
        wanted, skipped, total = [], [], 0
        for info in infos:
            rel = _member_path(info.filename, prefix)
            if rel is None:
                if not info.filename.endswith("/"):
                    skipped.append(info.filename)
                continue
            limit = MAX_MEDIA if rel != "quiz.json" else 5 * 1024 * 1024
            if info.file_size > limit:
                raise StoreError(f"{rel} is too large")
            total += info.file_size
            if total > MAX_ZIP:
                raise StoreError("the quiz is too large")
            wanted.append((info, rel, limit))
        files = {}
        for info, rel, limit in wanted:
            with z.open(info) as f:
                data = f.read(limit + 1)       # never trust the size written in the zip
            if len(data) > limit:
                raise StoreError(f"{rel} is too large")
            files[rel] = data
    try:
        quiz = json.loads(files["quiz.json"].decode("utf-8-sig"))
    except (KeyError, ValueError, UnicodeDecodeError):
        raise StoreError("The quiz in this .zip can't be read.")
    norm, errors, warnings = quiz_mod.normalize(quiz)
    if errors:
        raise StoreError("the quiz has problems: " + "; ".join(errors[:10]))
    qid = new_id(root, norm.get("title"))
    tmp = os.path.join(root, f".import-{qid}")
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    try:
        for rel, data in files.items():
            if rel == "quiz.json":
                continue
            path = os.path.join(tmp, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        quiz_mod.save(tmp, quiz)
        os.replace(tmp, os.path.join(root, qid))
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    warnings += missing_media(norm, [r for r in files if r != "quiz.json"])
    return {"id": qid, "title": norm.get("title"), "warnings": warnings, "skipped": skipped}

"""Editor file operations: save, media, delete to trash, .zip export/import (incl. unsafe zips)."""
import copy
import io
import json
import os
import unittest
import zipfile

from helpers import SAMPLE_QUIZ, TempDir, write_quiz

from gsb_hub import quiz as quiz_mod
from gsb_hub import quizstore as qs


def make_zip(files: dict, method=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", method) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def quiz_bytes(**changes) -> bytes:
    q = copy.deepcopy(SAMPLE_QUIZ)
    q.update(changes)
    return json.dumps(q).encode()


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()
        self.root = os.path.join(self.tmp.path, "quizzes")
        write_quiz(self.tmp.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ids_from_titles(self):
        self.assertEqual(qs.slug("Æblequiz på fredag!"), "aeblequiz-paa-fredag")
        self.assertEqual(qs.slug("???"), "quiz")
        self.assertEqual(qs.new_id(self.root, "Test quiz"), "test-quiz-2")

    def test_save_new_and_work_in_progress(self):
        q = copy.deepcopy(SAMPLE_QUIZ)
        q["title"] = "My new quiz"
        r = qs.save(self.root, None, q)
        self.assertEqual((r["id"], r["errors"]), ("my-new-quiz", []))
        self.assertEqual(quiz_mod.load(os.path.join(self.root, "my-new-quiz"))["title"], "My new quiz")
        # half-done question: still saved, problems listed, the host can't load it yet
        q["rounds"][0]["questions"][0]["text"] = ""
        r = qs.save(self.root, "my-new-quiz", q)
        self.assertTrue(r["errors"])
        self.assertIn("add a question text", r["errors"][0])
        got = qs.read(self.root, "my-new-quiz")
        self.assertEqual(got["quiz"]["rounds"][0]["questions"][0]["text"], "")
        self.assertFalse([x for x in quiz_mod.list_quizzes(self.root) if x["id"] == "my-new-quiz"][0]["ok"])
        with self.assertRaises(qs.StoreError):
            qs.save(self.root, None, {"title": "no rounds"})
        with self.assertRaises(qs.StoreError):
            qs.read(self.root, "../etc")

    def test_media_names_duplicates_and_missing(self):
        p1 = qs.save_media(self.root, "test-quiz", "Min Hest (1).JPG", b"one")
        self.assertEqual(p1, "media/Min-Hest-1.jpg")
        self.assertEqual(qs.save_media(self.root, "test-quiz", "Min Hest (1).JPG", b"one"), p1)   # same file again
        self.assertEqual(qs.save_media(self.root, "test-quiz", "Min Hest (1).JPG", b"two"), "media/Min-Hest-1-2.jpg")
        self.assertEqual(qs.save_media(self.root, "test-quiz", "../../evil.mp3", b"x"), "media/evil.mp3")
        for bad in ("run.exe", "page.html", "noext"):
            with self.assertRaises(qs.StoreError):
                qs.save_media(self.root, "test-quiz", bad, b"x")
        with self.assertRaises(qs.StoreError):
            qs.save_media(self.root, "nope", "a.jpg", b"x")
        q = qs.read(self.root, "test-quiz")["quiz"]
        q["rounds"][0]["questions"][0]["picture"] = "media/gone.png"
        r = qs.save(self.root, "test-quiz", q)
        self.assertTrue(any("gone.png is missing" in w for w in r["warnings"]))
        self.assertIn("media/evil.mp3", r["media"])

    def test_delete_moves_to_trash(self):
        trash = os.path.join(self.tmp.path, "trash")
        dest = qs.delete(self.root, trash, "test-quiz")
        self.assertFalse(os.path.exists(os.path.join(self.root, "test-quiz")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "quiz.json")))

    def test_export_import_round_trip(self):
        qs.save_media(self.root, "test-quiz", "pic.png", b"\x89PNG fake")
        q = qs.read(self.root, "test-quiz")["quiz"]
        q["rounds"][0]["questions"][0]["picture"] = "media/pic.png"
        q["settings"] = {"buzz_points": 500}
        qs.save(self.root, "test-quiz", q)
        z = qs.export_zip(self.root, "test-quiz")
        self.assertEqual(sorted(zipfile.ZipFile(io.BytesIO(z)).namelist()), ["media/pic.png", "quiz.json"])
        r = qs.import_zip(self.root, z)
        self.assertEqual(r["id"], "test-quiz-2")
        got = quiz_mod.load(os.path.join(self.root, r["id"]))
        self.assertEqual(got["settings"], {"buzz_points": 500})
        self.assertEqual(got["rounds"][0]["questions"][0]["picture"], "media/pic.png")
        with open(os.path.join(self.root, r["id"], "media", "pic.png"), "rb") as f:
            self.assertEqual(f.read(), b"\x89PNG fake")

    def test_import_accepts_one_top_folder_and_skips_junk(self):
        z = make_zip({"My quiz/quiz.json": quiz_bytes(title="Folder quiz"), "My quiz/media/a.mp3": b"snd",
                      "My quiz/Thumbs.db": b"x", "__MACOSX/My quiz/._quiz.json": b"x", "My quiz/notes.txt": b"x"})
        r = qs.import_zip(self.root, z)
        self.assertEqual(r["id"], "folder-quiz")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "folder-quiz", "media", "a.mp3")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "folder-quiz", "notes.txt")))
        self.assertIn("My quiz/notes.txt", r["skipped"])

    def test_unsafe_or_broken_zips_are_refused(self):
        cases = {
            "not a zip": b"hello",
            "no quiz.json": make_zip({"readme.txt": b"x"}),
            "traversal": make_zip({"quiz.json": quiz_bytes(), "media/../../evil.jpg": b"x"}),
            "drive": make_zip({"quiz.json": quiz_bytes(), "media/C:evil.jpg": b"x"}),
            "bad json": make_zip({"quiz.json": b"{nope"}),
            "bad quiz": make_zip({"quiz.json": json.dumps({"title": "x", "rounds": []}).encode()}),
            "two quizzes": make_zip({"a/quiz.json": quiz_bytes(), "b/quiz.json": quiz_bytes()}),
        }
        for what, data in cases.items():
            with self.subTest(what):
                with self.assertRaises(qs.StoreError):
                    qs.import_zip(self.root, data)
        self.assertEqual(sorted(os.listdir(self.root)), ["test-quiz"])     # nothing half-imported

    def test_zip_bomb_limits(self):
        old = qs.MAX_MEDIA
        qs.MAX_MEDIA = 1000
        try:
            big = make_zip({"quiz.json": quiz_bytes(), "media/big.wav": b"\0" * 5000})
            with self.assertRaises(qs.StoreError):
                qs.import_zip(self.root, big)
            # a zip that lies about the size: patch the declared size in both headers
            ok = make_zip({"quiz.json": quiz_bytes(), "media/lie.wav": b"\0" * 5000})
            lied = ok.replace((5000).to_bytes(4, "little"), (10).to_bytes(4, "little"))
            with self.assertRaises((qs.StoreError, zipfile.BadZipFile)):
                qs.import_zip(self.root, lied)
        finally:
            qs.MAX_MEDIA = old
        self.assertEqual(sorted(os.listdir(self.root)), ["test-quiz"])


if __name__ == "__main__":
    unittest.main()

"""The quiz checker command (python -m gsb_hub.quizcheck). Test quizzes only."""
import contextlib
import io
import json
import os
import shutil
import unittest
import zipfile

from helpers import SAMPLE_QUIZ, TempDir

from gsb_hub import quizcheck

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = quizcheck.main(list(args))
    return code, out.getvalue()


class QuizCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, data):
        folder = os.path.join(self.tmp.path, name)
        os.makedirs(folder)
        with open(os.path.join(folder, "quiz.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        return folder

    def test_templates_pass(self):
        tdir = os.path.join(HUB, "quiz-templates")
        folders = [os.path.join(tdir, n) for n in sorted(os.listdir(tdir))]
        code, out = run(*folders)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("OK  "), len(folders))

    def test_errors_warnings_and_json(self):
        good = self.write("good", SAMPLE_QUIZ)
        bad_data = json.loads(json.dumps(SAMPLE_QUIZ))
        bad_data["rounds"][1]["questions"][0]["correct"] = "D"
        bad_data["rounds"][1]["questions"][0]["options"] = ["One", "Two"]
        bad_data["rounds"][0]["questions"][0]["picture"] = "media/missing.jpg"
        bad = self.write("bad", bad_data)
        code, out = run(good, os.path.join(bad, "quiz.json"))
        self.assertEqual(code, 1)
        self.assertIn("pick the right answer (A, B)", out)
        self.assertIn("missing.jpg is missing", out)
        code, out = run(good, "--json")
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual((res[0]["questions"], res[0]["errors"]), (4, []))
        code, out = run(os.path.join(self.tmp.path, "nothing-here"))
        self.assertEqual(code, 1)
        self.assertEqual(run()[0], 2)

    def test_zip(self):
        p = os.path.join(self.tmp.path, "q.zip")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("my-quiz/quiz.json", json.dumps(SAMPLE_QUIZ))
        self.assertEqual(run(p)[0], 0)
        with open(os.path.join(self.tmp.path, "not.zip"), "wb") as f:
            f.write(b"nope")
        code, out = run(os.path.join(self.tmp.path, "not.zip"))
        self.assertEqual(code, 1)
        self.assertIn("not a .zip", out)


if __name__ == "__main__":
    unittest.main()

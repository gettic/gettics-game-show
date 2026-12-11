"""The editor's JavaScript (spreadsheet import, zip) run in headless Edge/Chrome; skipped when no browser is found
(e.g. on the Pi or in WSL). Also: the editor's generated files are up to date."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

from helpers import TempDir

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "tools"))

import make_editor_files  # noqa: E402
from show_screens import Shooter, find_browser  # noqa: E402

from gsb_hub.auth import HostAuth  # noqa: E402
from gsb_hub.hub import Hub  # noqa: E402
from gsb_hub.web import serve  # noqa: E402


class GeneratedFilesTest(unittest.TestCase):
    def test_editor_files_are_up_to_date(self):
        self.assertEqual(make_editor_files.out_of_date(), [], "run: python tools/make_editor_files.py")

    def test_xlsx_template_is_a_proper_workbook(self):
        import io
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(make_editor_files.xlsx_bytes()))
        names = set(z.namelist())
        self.assertTrue({"[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/styles.xml"} <= names)
        from xml.dom import minidom
        for n in names:
            minidom.parseString(z.read(n))            # every part is well-formed XML
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
        for col in make_editor_files.COLUMNS:
            self.assertIn(f">{col}</t>", sheet)
        self.assertEqual(len(re.findall(r"<row ", sheet)), 1 + len(make_editor_files.EXAMPLES))


@unittest.skipUnless(find_browser(), "needs Edge or Chrome (Windows PC)")
class EditorJsTest(unittest.TestCase):
    def test_sheet_and_zip_code(self):
        tmp = TempDir("gsb_editor_js_")
        hub = Hub(tmp.path, "none")
        hub.start()
        srv = serve(hub, HostAuth(os.path.join(tmp.path, "config")), "127.0.0.1", 0, trust_loopback=True)
        profile = tempfile.mkdtemp(prefix="gsb_editor_js_profile_")
        try:
            sh = Shooter(find_browser(), srv.server_address[1], tmp.path, profile)
            for budget in (5000, 15000, 30000):             # busy PC: the self-test may still say "running"
                dom = sh.dump("/editor/test.html", budget=budget)
                m = re.search(r'<pre id="result">(.*?)</pre>', dom, re.S)
                if m and m.group(1).strip() not in ("", "running"):
                    break
            if not dom.strip() and sys.platform.startswith("linux"):
                # the browser itself didn't start (no page at all): a CI machine problem, not an editor bug
                self.skipTest("headless browser gave no page on this Linux machine: " + sh.last_err.strip()[-300:])
            self.assertIsNotNone(m, dom[:500] + "\n--- browser stderr ---\n" + sh.last_err)
            self.assertNotEqual(m.group(1).strip(), "running", "the editor self-test never finished")
            res = json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
            self.assertEqual(res["fails"], [])
            self.assertGreaterEqual(res["passed"], 25)
        finally:
            srv.shutdown()
            srv.server_close()
            hub.stop()
            tmp.cleanup()
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

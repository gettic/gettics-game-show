"""Make the quiz templates' pictures from code (no photos, nothing downloaded):

  quiz-templates/<template>/bake/<name>.html   draws the picture on a canvas and prints it as a JPEG data: URL
  quiz-templates/<template>/media/<name>.jpg   written by this script

  python tools/bake_template_pictures.py

Runs headless Edge/Chrome (nothing on screen). Then run tools/make_editor_files.py, which puts the pictures into
data.js so a new quiz made from the template gets them.
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import sys
import tempfile

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HUB, "tools"))

from show_screens import Shooter, find_browser  # noqa: E402


def main() -> int:
    browser = find_browser()
    if not browser:
        print("No headless browser found (Edge, Chrome or Chromium).")
        return 2
    profile = tempfile.mkdtemp(prefix="gsb_bake_tpl_")
    bad = 0
    try:
        sh = Shooter(browser, 0, profile, profile)
        root = os.path.join(HUB, "quiz-templates")
        for tpl in sorted(os.listdir(root)):
            bake = os.path.join(root, tpl, "bake")
            if not os.path.isdir(bake):
                continue
            for fn in sorted(os.listdir(bake)):
                if not fn.endswith(".html"):
                    continue
                url = "file:///" + os.path.join(bake, fn).replace("\\", "/").replace("!", "%21")
                dom = sh.dump(url, budget=3000)
                m = re.search(r'<pre id="out">data:image/jpeg;base64,([A-Za-z0-9+/=]+)</pre>', dom)
                if not m:
                    print("FAIL", tpl, fn, sh.last_err[-300:])
                    bad += 1
                    continue
                data = base64.b64decode(m.group(1))
                out = os.path.join(root, tpl, "media", fn[:-5] + ".jpg")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(data)
                print(f"wrote {out} ({len(data) // 1024} KB)")
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

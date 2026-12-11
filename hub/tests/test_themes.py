"""Every show theme in web/themes is complete: theme.json, its CSS, background, fonts (each with its OFL.txt),
sounds, the same A-D answer colors/shapes and buzzer LED colors as the default, and the hub/editor pick it up."""
import json
import os
import re
import unittest

from helpers import TempDir, make_game, write_quiz

from gsb_hub.hub import Hub

HUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES = os.path.join(HUB, "web", "themes")


def themes():
    return sorted(n for n in os.listdir(THEMES) if os.path.isfile(os.path.join(THEMES, n, "theme.json")))


def load(name):
    with open(os.path.join(THEMES, name, "theme.json"), encoding="utf-8") as f:
        return json.load(f)


class ThemeFilesTest(unittest.TestCase):
    def test_the_themes_are_there(self):
        self.assertTrue({"primetime", "studio", "arcade", "christmas", "brutalist", "aurora", "blueprint", "deco"} <= set(themes()))

    def test_each_theme_is_complete(self):
        base = load("primetime")
        for name in themes():
            with self.subTest(theme=name):
                folder = os.path.join(THEMES, name)
                t = load(name)
                self.assertTrue(t.get("name"))
                css_path = os.path.join(folder, t.get("css", "theme.css"))
                self.assertTrue(os.path.isfile(css_path))
                with open(css_path, encoding="utf-8") as f:
                    css = f.read()
                # every url(...) in the CSS (fonts, background) exists inside the theme folder
                urls = re.findall(r"url\(([^)#]+)\)", css)
                self.assertTrue(urls)
                for u in urls:
                    u = u.strip("'\" ")
                    self.assertFalse(u.startswith(("http:", "https:", "/")), u)      # no outside files
                    self.assertTrue(os.path.isfile(os.path.join(folder, u)), f"{name}: missing {u}")
                # every font file sits next to its OFL licence, and theme.json lists the licences
                for u in urls:
                    if u.endswith((".ttf", ".otf", ".woff2")):
                        self.assertTrue(os.path.isfile(os.path.join(folder, os.path.dirname(u), "OFL.txt")), u)
                for lic in t["fonts"]["licenses"]:
                    self.assertTrue(os.path.isfile(os.path.join(folder, lic)), lic)
                # same answer colors/shapes and buzzer LED colors in every theme (the user's rule)
                self.assertEqual(t["answers"], base["answers"])
                self.assertEqual(t["led_colors"], base["led_colors"])
                for k in ("--A", "--B", "--C", "--D"):
                    m = re.search(re.escape(k) + r":\s*(#[0-9a-fA-F]{6})", css)
                    self.assertIsNotNone(m, k)
                    self.assertEqual(m.group(1).lower(), t["answers"][k[-1]]["color"].lower())
                # sounds resolve (a theme may share primetime's by a ../primetime/ path)
                for s in t.get("sounds", {}).values():
                    p = os.path.normpath(os.path.join(folder, s))
                    self.assertTrue(p.startswith(THEMES + os.sep) and os.path.isfile(p), s)


class ThemeLoadingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TempDir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_quiz_picks_a_theme_and_the_show_gets_it(self):
        write_quiz(self.tmp.path, quiz_id="xmas", theme="christmas")
        hub = Hub(self.tmp.path, "none")
        g, _ = make_game(1)
        hub.hub_load_quiz(g, "xmas")
        self.assertEqual(g.snapshot("show")["theme"], "christmas")
        self.assertEqual(g.answer_colors, load("christmas")["led_colors"]["answers"])

    def test_unknown_theme_falls_back_to_primetime(self):
        hub = Hub(self.tmp.path, "none")
        self.assertEqual(hub.theme_info("no-such-theme")["name"], load("primetime")["name"])
        self.assertEqual(hub.theme_info("../etc")["name"], load("primetime")["name"])
        self.assertEqual(hub.theme_info("arcade")["name"], "Neon arcade")

    def test_editor_lists_every_theme_default_first(self):
        with open(os.path.join(HUB, "web", "editor", "data.js"), encoding="utf-8") as f:
            txt = f.read()
        data = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])      # window.GSB_EDITOR_DATA = {...};
        listed = list(data["themes"])                                     # dict order = dropdown order
        self.assertEqual(listed[0], "primetime")
        self.assertEqual(sorted(listed), themes())


if __name__ == "__main__":
    unittest.main()

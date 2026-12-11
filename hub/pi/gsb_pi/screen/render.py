"""Draw layout steps: with Pillow (on the Pi) or as SVG (previews on a PC, no Pillow needed). Plus RGB565."""
from __future__ import annotations

import os
from xml.sax.saxutils import escape

from .layout import BG, H, W

FONT_DIRS = (
    ("web", "themes", "primetime", "fonts", "barlow"),          # inside the app folder
)
DEJAVU = {True: "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
          False: "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"}


def font_file(app_dir: str, bold: bool) -> str | None:
    for parts in FONT_DIRS:
        f = os.path.join(app_dir, *parts, "Barlow-SemiBold.ttf" if bold else "Barlow-Medium.ttf")
        if os.path.isfile(f):
            return f
    return DEJAVU[bold] if os.path.isfile(DEJAVU[bold]) else None


class PilRenderer:
    """Pillow drawing (python3-pil on the Pi)."""

    def __init__(self, app_dir: str):
        from PIL import ImageFont  # noqa: F401  (fails early if Pillow is missing)
        self.app_dir = app_dir
        self.fonts = {}

    def font(self, size: int, bold: bool):
        from PIL import ImageFont
        key = (size, bold)
        if key not in self.fonts:
            f = font_file(self.app_dir, bold)
            self.fonts[key] = ImageFont.truetype(f, size) if f else ImageFont.load_default()
        return self.fonts[key]

    def measure(self, text: str, size: int, bold: bool = True) -> float:
        return self.font(size, bold).getlength(text)

    def draw(self, ops):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        for op in ops:
            if op[0] == "rect":
                _, x, y, w, h, c = op
                if w > 0 and h > 0:
                    d.rectangle([x, y, x + w - 1, y + h - 1], fill=c)
            elif op[0] == "text":
                _, x, y, text, size, c, bold = op
                d.text((x, y), text, font=self.font(size, bold), fill=c)
        return img


def to_svg(ops, font_dir: str | None = None, scale: int = 1) -> str:
    """The same drawing as SVG (fonts from the app folder), for headless previews."""
    faces = ""
    if font_dir:
        url = "file:///" + font_dir.replace("\\", "/").lstrip("/")
        faces = (f"@font-face{{font-family:B;font-weight:600;src:url('{url}/Barlow-SemiBold.ttf')}}"
                 f"@font-face{{font-family:B;font-weight:500;src:url('{url}/Barlow-Medium.ttf')}}")
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * scale}" height="{H * scale}" viewBox="0 0 {W} {H}">',
           f"<style>{faces}text{{font-family:B,'DejaVu Sans',sans-serif;dominant-baseline:text-before-edge}}</style>",
           f'<rect width="{W}" height="{H}" fill="{BG}"/>']
    for op in ops:
        if op[0] == "rect":
            _, x, y, w, h, c = op
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')
        else:
            _, x, y, text, size, c, bold = op
            out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{600 if bold else 500}" '
                       f'fill="{c}">{escape(text)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def rgb565(pixels, width: int, height: int) -> bytes:
    """(r, g, b) pixels -> big-endian RGB565 bytes, as the ST7789 wants them."""
    out = bytearray(width * height * 2)
    i = 0
    for r, g, b in pixels:
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        out[i] = v >> 8
        out[i + 1] = v & 0xFF
        i += 2
    return bytes(out)

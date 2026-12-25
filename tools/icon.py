#!/usr/bin/env python3
"""Draw the catalog icon as a 64 px PNG: a folded news page with flood waves
over its lower half, in the default style's palette.

No third-party logo. stac-js rejects SVG icons, hence PNG.

    python3 tools/icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "catalog" / "_assets" / "icon.png"
S = 256  # drawn at 4x, saved at 64 px
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=48, fill=255)
img.paste(Image.new("RGBA", (S, S), "#fdf1e6"), (0, 0), mask)
d = ImageDraw.Draw(img)
# The page, with headline and text lines.
d.rounded_rectangle([56, 30, 200, 200], radius=10, fill="#ffffff", outline="#4d4d4d", width=6)
d.rectangle([76, 52, 180, 70], fill="#b13f64")
for y in (88, 108, 128):
    d.line([(76, y), (180, y)], fill="#9e9e9e", width=6)
# Three waves across the lower half, darker towards the bottom.
for i, colour in enumerate(("#f59e72", "#ef6a4c", "#b13f64")):
    y = 150 + i * 28
    pts = [(x, y + (10 if (x // 32) % 2 else -10)) for x in range(16, 256, 32)]
    d.line(pts, fill=colour, width=14, joint="curve")
img.resize((64, 64), Image.LANCZOS).save(OUT)
print(OUT)

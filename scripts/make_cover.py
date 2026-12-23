#!/usr/bin/env python3
"""Reels cover (qapaq) for a Zülmət video.

usage: make_cover.py <video.mp4> <out.jpg> --sirr 1 --title "Səni yoran|iş *deyil*" [--at 1.33] [--font assets/fonts/CaveatBrush-Regular.ttf]

- takes the clean frame at --at seconds (default 1.33: the eyes are lit right after the snap and the first caption
  word has not appeared yet; check that the frame you pick has no caption);
- darkens the torso area so the text reads;
- writes "SİRR N" small in ember orange, then the title (3-5 words) in Caveat Brush: "|" breaks the line, *word*
  is drawn in ember orange (one word);
- the font size is set automatically so each line fits 86 % of the width, the second title line a bit bigger;
- everything stays inside the centre 3:4 crop (y 240-1680 on 1080x1920), which Instagram shows on the profile grid.
"""
import subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

a = sys.argv[1:]
def opt(n, d=None): return a[a.index(n) + 1] if n in a else d
video, out = a[0], a[1]
ROOT = Path(__file__).resolve().parent.parent
FONT = opt("--font", str(ROOT / "assets/fonts/CaveatBrush-Regular.ttf"))
at = float(opt("--at", "1.33")); sirr = opt("--sirr", "1"); title = opt("--title")
if not title: raise SystemExit(__doc__)
EMBER, WHITE = (255, 122, 40), (245, 240, 232)

with tempfile.TemporaryDirectory() as td:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(at), "-i", video, "-frames:v", "1", f"{td}/f.png"], check=True)
    im = Image.open(f"{td}/f.png").convert("RGB")
W, H = im.size; s = W / 1080
arr = np.asarray(im).astype(float); y = np.arange(H)[:, None, None]
k = 1 - 0.55 * np.clip((y - 930 * s) / (150 * s), 0, 1) * np.clip((1700 * s - y) / (150 * s), 0, 1)
im = Image.fromarray((arr * k).astype("uint8"))

def parts_of(line):
    out = []
    for i, p in enumerate(line.split("*")):
        if p: out.append((p, EMBER if i % 2 else WHITE))
    return out

def fit(parts, maxsize):
    size = maxsize
    while size > 40:
        f = ImageFont.truetype(FONT, int(size * s))
        if sum(f.getlength(t) for t, _ in parts) <= 0.86 * W: return f
        size -= 5
    return ImageFont.truetype(FONT, int(40 * s))

def draw(parts, f, top):
    w = sum(f.getlength(t) for t, _ in parts); x = (W - w) / 2
    for t, c in parts:
        sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).text((x + 4 * s, top + 6 * s), t, font=f, fill=255, stroke_width=int(8 * s))
        im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(12 * s)))
        ImageDraw.Draw(im).text((x, top), t, font=f, fill=c, stroke_width=max(1, int(2 * s)), stroke_fill=(10, 8, 6))
        x += f.getlength(t)
    return f.getbbox("Ag")[3]

lines = title.split("|")
fonts = [fit(parts_of(l), 205 if i == 0 else 250) for i, l in enumerate(lines)]
top = 985 * s
top += draw([(f"SİRR {sirr}", EMBER)], ImageFont.truetype(FONT, int(84 * s)), top) + 10 * s
for l, f in zip(lines, fonts):
    top += draw(parts_of(l), f, top) * 0.92
if top > 1680 * s:
    print(f"warning: the title ends at y {top/s:.0f}, below the 3:4 crop (1680): shorten it")
im.save(out, quality=95)
print("cover written", out)

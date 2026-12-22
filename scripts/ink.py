#!/usr/bin/env python3
"""Ink-on-paper look (Zülmət v2): turns still illustrations into a moving paper-cutout shot.

Pieces used by the renderer:
  paper_overlay(W,H,seed)   creases, folds, stains, grain (multiply layer)
  torn_mask(W,H,seed)        ragged torn-paper frame (alpha), black outside
  eye_glow(img, eyes, k)     turns the white eyes ember-orange and adds a halo (k = 0..1 intensity)
  place(img, W, H, zoom, cx, cy, dx, dy, rot)   camera move + cutout "boil" jitter
  Captions                   handwritten (Caveat Brush) word-by-word captions
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "fonts" / "CaveatBrush-Regular.ttf"


def _noise(h, w, scale, rng):
    small = rng.random((max(2, h // scale), max(2, w // scale)))
    return np.asarray(Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)) / 255.0


def paper_overlay(W, H, seed=1):
    rng = np.random.default_rng(seed)
    base = 0.92 + 0.08 * _noise(H, W, 180, rng) + 0.04 * (_noise(H, W, 6, rng) - 0.5)
    y, x = np.mgrid[0:H, 0:W]
    # two folds: one vertical, one horizontal, each a dark line with a lighter side
    for pos, axis in [(W * (0.48 + 0.06 * rng.random()), "v"), (H * (0.55 + 0.1 * rng.random()), "h")]:
        d = (x - pos) if axis == "v" else (y - pos)
        d = d + 6 * (_noise(H, W, 300, rng) - 0.5)
        base *= 1 - 0.10 * np.exp(-(d / 2.2) ** 2)
        base *= 1 + 0.05 * np.exp(-((d - 5) / 6) ** 2)
    # a few stains
    for _ in range(4):
        cx, cy, r = rng.random() * W, rng.random() * H, 60 + rng.random() * 160
        rr = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
        base *= 1 - 0.05 * np.clip(1 - rr, 0, 1) * (0.6 + 0.4 * _noise(H, W, 40, rng))
    vig = 1 - 0.35 * (((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2) ** 1.4
    return np.clip(base * vig, 0, 1)[..., None]


def torn_mask(W, H, seed=2, inset=0.035):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W]
    m = inset * W
    rough = 10 * (_noise(H, W, 14, rng) - 0.5) + 18 * (_noise(H, W, 90, rng) - 0.5)
    d = np.minimum.reduce([x - m, W - m - x, y - m, H - m - y]) + rough
    return np.clip(d / 3.0, 0, 1)[..., None]


def eye_glow(img, eyes, k, color=(255, 120, 30)):
    """img: RGB float 0..1 (H,W,3) in source space. eyes: [(x,y,r)]. k: 0..1"""
    if k <= 0:
        return img
    H, W, _ = img.shape
    out = img.copy()
    y, x = np.mgrid[0:H, 0:W]
    c = np.array(color) / 255.0
    halo = np.zeros((H, W))
    for ex, ey, r in eyes:
        d = np.sqrt((x - ex) ** 2 + (y - ey) ** 2)
        inside = np.clip((r * 1.1 - d) / 3, 0, 1)
        bright = np.clip((img.mean(axis=2) - 0.55) / 0.35, 0, 1) * inside
        out = out * (1 - bright[..., None] * k) + (c * 1.0 + 0.25) [None, None, :].clip(0, 1) * bright[..., None] * k
        core = np.exp(-(d / (r * 0.35)) ** 2) * inside
        out = out + np.array([1.0, 0.9, 0.7]) * core[..., None] * 0.6 * k
        halo += np.exp(-(d / (r * 2.6)) ** 2) * 0.9 + np.exp(-(d / (r * 7)) ** 2) * 0.35
    out = out + c[None, None, :] * halo[..., None] * k * 0.55
    return np.clip(out, 0, 1)


def place(src, W, H, zoom=1.0, cx=0.5, cy=0.5, dx=0.0, dy=0.0, rot=0.0):
    """Cover-fit src into WxH, zoomed around (cx,cy) in src fractions, shifted by dx,dy pixels, rotated."""
    sw, sh = src.size
    base = max(W / sw, H / sh) * zoom
    nw, nh = int(sw * base), int(sh * base)
    im = src.resize((nw, nh), Image.LANCZOS)
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=False, fillcolor=(0, 0, 0))
    left = int(cx * nw - W / 2 - dx)
    top = int(cy * nh - H / 2 - dy)
    left = max(0, min(nw - W, left)); top = max(0, min(nh - H, top))
    return im.crop((left, top, left + W, top + H))


class Captions:
    def __init__(self, W, H, size=86, y=0.17):
        self.W, self.H, self.y = W, H, y
        self.f = ImageFont.truetype(str(FONT), size)
        self.size = size

    def draw(self, img, words, t, maxw=0.82, emph=()):
        """words: [(text, t0)] — each word appears at t0 with a small drop-in."""
        d = ImageDraw.Draw(img)
        sp = self.size * 0.28
        widths = [d.textlength(w, font=self.f) for w, _ in words]
        rows, cur, cw = [], [], 0
        for i, wd in enumerate(widths):
            if cur and cw + sp + wd > self.W * maxw:
                rows.append(cur); cur, cw = [], 0
            cur.append(i); cw += (sp if len(cur) > 1 else 0) + wd
        rows.append(cur)
        lh = self.size * 1.05
        txt = Image.new("RGBA", img.size, (0, 0, 0, 0)); dt = ImageDraw.Draw(txt)
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
        for r, row in enumerate(rows):
            rw = sum(widths[i] for i in row) + sp * (len(row) - 1)
            x = (self.W - rw) / 2; y = self.H * self.y + r * lh
            for i in row:
                w, t0 = words[i]
                a = min(1.0, max(0.0, (t - t0) / 0.08))
                if a > 0:
                    drop = (1 - a) * 10
                    col = (236, 110, 40) if w.lower().strip(".,!?") in emph else (246, 242, 234)
                    ds.text((x + 4, y + 6 - drop), w, font=self.f, fill=(0, 0, 0, int(220 * a)))
                    dt.text((x, y - drop), w, font=self.f, fill=(*col, int(255 * a)))
                x += widths[i] + sp
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
        img.alpha_composite(txt)

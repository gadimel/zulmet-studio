#!/usr/bin/env python3
"""Reels covers (qapaq) for a Zülmət episode, drawn on their own from the source art (not a video frame).

usage: make_cover.py <episode.json> <out_dir> [name ...]

Reads the episode's "post"."covers" list and writes <out_dir>/qapaq-<name>.jpg (1080x1920) for each cover,
a small preview of each, and <out_dir>/qapaq-hamisi.jpg with all covers side by side.
Every cover is composed at 2x (2160x3840) and scaled down, so lines stay sharp.

A cover:
{
  "name": "yaxin",
  # no word and no number on covers (Elcan Dec 23 2026): only the picture and the title
  "title": "Səni yoran|iş *deyil*",     # "|" breaks the line, *word* is ember orange (one word), 3-5 words
  "title_y": 1010,                     # top of the title block in 1080x1920 pixels; title and subject stay in y 240-1680
  "tint": [0.80, 0.84, 0.95],          # cold blue-grey, as in the video
  "vignette": 0.55,                    # 0..1
  "dark_bands": [[900, 1700, 0.55]],   # darken y0..y1 (1080 scale) by this much, behind the text
  "layers": [                          # drawn in order
    {"image": "../covers/up/char-head.png",   # path relative to the episode file
     "char_box": [165, 75, 565, 525],          # entity pictures: which part of rigs/k1/char.png (768 px) this file shows
     "crop": [0, 0, 3200, 3600],               # part of the file to use (file pixels); default: all
     "center": [0.5, 0.30], "width": 1.25,     # where its middle goes (canvas fractions) and its width (x canvas width)
     "cut": true,                              # only the entity, background removed (needs char_box)
     "silhouette": 0.0,                        # 0..1: draw the cut-out as a flat dark shadow (with "blur")
     "blur": 0, "opacity": 1.0, "brightness": 1.0, "contrast": 1.0, "mirror": false,
     "fade": [0.0, 0.25],                      # fade to black over this share of the layer's top / bottom
     "glow": 1.0,                              # ember eyes (entity layers), 0 = dark eyes
     "rotate": 0, "multiply": false,           # degrees; multiply: a shadow that only darkens light areas
     "eye_fill": false}                        # fill the eyes with light first (small or dark eyes), pupils go
  ],
  "lights": [[x, y, radius, strength]]          # warm light spots (1080 scale), e.g. on reaching fingers
}
Make sharper source pictures with the `upscale` workflow (scale 4 for close-ups): see SKILL.md section 6.
Check every cover full size and as a thumbnail: hands, eyes, edges, letters (Azerbaijani ə ş ı ğ ü ö ç İ).
"""
import json, sys
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from ink import paper_overlay, torn_mask, eye_glow
from rig import figure_mask

FONT = str(ROOT / "assets/fonts/CaveatBrush-Regular.ttf")
W, H = 2160, 3840; S = 2.0                       # canvas, and its scale against 1080x1920
EMBER, WHITE = (255, 122, 40), (245, 240, 232)
STOPS = [(0.00, (0.07, 0.08, 0.10)), (0.35, (0.27, 0.31, 0.32)), (0.65, (0.55, 0.57, 0.50)), (1.00, (0.90, 0.85, 0.74))]

def pale(L, tint):
    L = np.clip(L, 0, 1)                         # a cubic resize overshoots past 1, which no colour stop covers
    o = np.zeros(L.shape + (3,), np.float32)
    for (a, ca), (b, cb) in zip(STOPS[:-1], STOPS[1:]):
        m = (L >= a) & (L <= b); k = ((L - a) / (b - a))[..., None]
        o = np.where(m[..., None], np.array(ca) * (1 - k) + np.array(cb) * k, o)
    return o * np.array(tint, np.float32)

_RIG = None
def entity():
    """the approved entity's outline and eyes on rigs/k1/char.png (768 px)"""
    global _RIG
    if _RIG is None:
        cfg = json.loads((ROOT / "rigs/k1-ink-shadow.json").read_text())
        img = cv2.imread(str(ROOT / "rigs/k1/char.png"))
        m = figure_mask(img, cfg["rect"], extra=cfg.get("extra"), hands=cfg.get("hands"))
        _RIG = (m.astype(np.float32), cfg["eyes"])
    return _RIG

def layer(canvas, alpha_acc, L, base, tint, eyes_out):
    img = cv2.imread(str(base / L["image"]), cv2.IMREAD_COLOR)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    ih, iw = g.shape
    x0, y0, x1, y1 = L.get("crop", [0, 0, iw, ih])
    a = np.ones_like(g); eyes = []
    if "char_box" in L:
        m, ce = entity(); bx0, by0, bx1, by1 = L["char_box"]
        sx, sy = iw / (bx1 - bx0), ih / (by1 - by0)
        mm = cv2.resize(m[by0:by1, bx0:bx1], (iw, ih), interpolation=cv2.INTER_LINEAR)
        if L.get("cut"):
            a = np.clip(cv2.GaussianBlur(mm, (0, 0), 1.2 * sx), 0, 1)
            a = a * np.clip((0.80 - cv2.GaussianBlur(g, (0, 0), 2 * sx)) / 0.24, 0, 1)   # light floor seen through the outline stays out
        eyes = [((ex - bx0) * sx, (ey - by0) * sy, r * sx) for ex, ey, r in ce]
        if L.get("cut"):                           # ...but the light eyes belong to the entity
            yy_, xx_ = np.mgrid[0:ih, 0:iw]
            for ex, ey, r in eyes:
                a = np.maximum(a, np.clip((r * 1.2 - np.sqrt((xx_ - ex) ** 2 + (yy_ - ey) ** 2)) / 3, 0, 1) * mm)
    g, a = g[y0:y1, x0:x1], a[y0:y1, x0:x1]
    eyes = [(ex - x0, ey - y0, r) for ex, ey, r in eyes]
    c = L.get("contrast", 1.0); b = L.get("brightness", 1.0)
    keep = np.zeros_like(g)                     # the eyes keep their light when the rest is darkened
    yy_, xx_ = np.mgrid[0:g.shape[0], 0:g.shape[1]]
    for ex, ey, r in eyes:
        keep = np.maximum(keep, np.clip((r * 1.15 - np.sqrt((xx_ - ex) ** 2 + (yy_ - ey) ** 2)) / 3, 0, 1))
    if L.get("glow", 1.0) > 0:                  # light grey hatching inside the eyes would glow in patches: lift it
        disk = np.zeros_like(g)
        for ex, ey, r in eyes:
            disk = np.maximum(disk, np.clip((r * 0.95 - np.sqrt((xx_ - ex) ** 2 + (yy_ - ey) ** 2)) / 3, 0, 1))
        if eyes:
            soft = cv2.GaussianBlur(g, (0, 0), max(1.0, 0.10 * eyes[0][2]))
            g = np.clip(g * (1 - disk) + (soft + 0.35) * disk, 0, 1)
    g = np.clip((g - 0.5) * c + 0.5, 0, 1) * (b + (1 - b) * keep)
    if L.get("rotate"):
        h_, w_ = g.shape; M = cv2.getRotationMatrix2D((w_ / 2, h_ / 2), L["rotate"], 1.0)
        g = cv2.warpAffine(g, M, (w_, h_), borderValue=0); a = cv2.warpAffine(a, M, (w_, h_), borderValue=0)
        eyes = [tuple(M @ np.array([ex, ey, 1.0])) + (r,) for ex, ey, r in eyes]
    if L.get("mirror"):
        g, a = g[:, ::-1], a[:, ::-1]; eyes = [(g.shape[1] - ex, ey, r) for ex, ey, r in eyes]
    tw = int(W * L.get("width", 1.0)); k = tw / g.shape[1]; th = int(g.shape[0] * k)
    g = cv2.resize(g, (tw, th), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    a = cv2.resize(a, (tw, th), interpolation=cv2.INTER_LINEAR)
    ft, fb = L.get("fade", [0, 0]); yy = np.linspace(0, 1, th)[:, None]
    f = np.ones((th, 1), np.float32)
    if ft: f = f * np.clip(yy / ft, 0, 1)
    if fb: f = f * np.clip((1 - yy) / fb, 0, 1)
    fl, fr = L.get("fade_x", [0, 0]); xx = np.linspace(0, 1, tw)[None, :]
    if fl: f = f * np.clip(xx / fl, 0, 1)
    if fr: f = f * np.clip((1 - xx) / fr, 0, 1)
    rgb = pale(g, tint) * f[..., None] if L.get("silhouette", 0) < 1 else np.zeros((th, tw, 3), np.float32)
    sil = L.get("silhouette", 0)
    if sil:
        dark = np.array([0.02, 0.02, 0.03], np.float32)
        rgb = rgb * (1 - sil) + dark * sil
        if L.get("blur"): a = cv2.GaussianBlur(a, (0, 0), L["blur"] * S)
    a = a * L.get("opacity", 1.0) * f            # a fade goes to transparent, so the layers below show through
    cx, cy = L.get("center", [0.5, 0.5]); X0 = int(cx * W - tw / 2); Y0 = int(cy * H - th / 2)
    xs, ys = max(0, X0), max(0, Y0); xe, ye = min(W, X0 + tw), min(H, Y0 + th)
    if xe <= xs or ye <= ys: return
    sub = (slice(ys - Y0, ye - Y0), slice(xs - X0, xe - X0))
    A = a[sub][..., None]
    if L.get("multiply"):     # a shadow falling on the picture: darkens light areas, dark ones stay as they are
        canvas[ys:ye, xs:xe] = canvas[ys:ye, xs:xe] * (1 - A * (1 - rgb[sub] / 0.3).clip(0, 1))
    else:
        canvas[ys:ye, xs:xe] = canvas[ys:ye, xs:xe] * (1 - A) + rgb[sub] * A
    if L.get("glow", 1.0) > 0:
        for ex, ey, r in eyes:
            eyes_out.append((X0 + ex * k, Y0 + ey * k, r * k, L.get("glow", 1.0), bool(L.get("silhouette") or L.get("eye_fill"))))

def number(im, cov):
    """The episode number only, never a word (Elcan Dec 23 2026: no "sirr" anywhere). It sits at the top right
    inside the 3:4 profile-grid crop (y 240-1680) and away from the Reels/TikTok buttons (right side, lower half).
    style: "line" ember 001 over a short ember line; "stamp" 001 in an ink circle; "plain" small cream № 001."""
    n = f"{int(cov.get('number', cov.get('sirr', 1))):03d}"; st = cov.get("number_style", "line")
    d = ImageDraw.Draw(im); cx, cy = cov.get("number_at", [960, 300]); cx, cy = cx * S, cy * S
    def shadowed(xy, t, f, fill, anchor="mm"):
        sh = Image.new("L", (W, H), 0); ImageDraw.Draw(sh).text((xy[0] + 3 * S, xy[1] + 4 * S), t, font=f, fill=255, anchor=anchor, stroke_width=int(6 * S))
        im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(8 * S)))
        ImageDraw.Draw(im).text(xy, t, font=f, fill=fill, anchor=anchor, stroke_width=int(1.5 * S), stroke_fill=(10, 8, 6))
    if st == "stamp":
        r = 62 * S
        for w_, c_ in ((int(7 * S), (0, 0, 0)), (int(4 * S), EMBER)):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=c_, width=w_)
        shadowed((cx, cy + 2 * S), n, ImageFont.truetype(FONT, int(58 * S)), EMBER)
    elif st == "plain":
        shadowed((cx, cy), "№ " + n, ImageFont.truetype(FONT, int(60 * S)), WHITE)
    else:
        shadowed((cx, cy), n, ImageFont.truetype(FONT, int(78 * S)), EMBER)
        d.line((cx - 52 * S, cy + 44 * S, cx + 52 * S, cy + 44 * S), fill=EMBER, width=int(4 * S))

def text(im, cov):
    d = ImageDraw.Draw(im)
    def parts_of(line):
        return [(p, EMBER if i % 2 else WHITE) for i, p in enumerate(line.split("*")) if p]
    def fit(parts, maxsize):
        size = maxsize
        while size > 40:
            f = ImageFont.truetype(FONT, int(size * S))
            if sum(f.getlength(t) for t, _ in parts) <= 0.86 * W: return f
            size -= 5
        return ImageFont.truetype(FONT, int(40 * S))
    def draw(parts, f, top):
        w = sum(f.getlength(t) for t, _ in parts); x = (W - w) / 2
        for t, c in parts:
            sh = Image.new("L", (W, H), 0)
            ImageDraw.Draw(sh).text((x + 4 * S, top + 6 * S), t, font=f, fill=255, stroke_width=int(8 * S))
            im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(12 * S)))
            ImageDraw.Draw(im).text((x, top), t, font=f, fill=c, stroke_width=int(2 * S), stroke_fill=(10, 8, 6))
            x += f.getlength(t)
        return f.getbbox("Ağ")[3]
    top = cov.get("title_y", 1000) * S
    top += ImageFont.truetype(FONT, int(84 * S)).getbbox("Ağ")[3] + 10 * S    # room the old label took: title stays put
    if cov.get("number_style"): number(im, cov)   # off by default: Elcan dropped the number too (Dec 23 2026)
    lines = cov["title"].split("|"); sizes = cov.get("title_size", [190] + [230] * (len(lines) - 1))
    for l, sz in zip(lines, sizes):
        top += draw(parts_of(l), fit(parts_of(l), sz), top) * 0.92
    return top / S

def make(cov, base, out_dir):
    tint = cov.get("tint", [0.80, 0.84, 0.95])
    canvas = np.zeros((H, W, 3), np.float32) + np.array(STOPS[0][1], np.float32) * np.array(tint)
    eyes = []
    for L in cov["layers"]:
        layer(canvas, None, L, base, tint, eyes)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    v = cov.get("vignette", 0.5)
    canvas *= (1 - v * np.clip((((x - W / 2) / (W / 2)) ** 2 + ((y - H / 2) / (H / 2)) ** 2) ** 1.2, 0, 1))[..., None]
    for y0, y1, amt in cov.get("dark_bands", []):
        y0, y1 = y0 * S, y1 * S; e = 120 * S
        band = np.clip((y - y0) / e, 0, 1) * np.clip((y1 - y) / e, 0, 1)
        canvas *= (1 - amt * band)[..., None]
    for lx, ly, lr, ls in cov.get("lights", []):   # warm ember light on a spot (1080 scale), e.g. reaching fingers
        d2 = ((x - lx * S) ** 2 + (y - ly * S) ** 2) / (lr * S) ** 2
        e_ = np.exp(-d2)[..., None]
        canvas = canvas * (1 + ls * e_ * np.array([1.0, 0.55, 0.30], np.float32)) + e_ * np.array([0.9, 0.38, 0.12], np.float32) * 0.05 * ls
    for ex, ey, r, kk, fill in eyes:
        if fill:                                  # a shadow's eyes: light them so they can glow
            yy0, yy1, xx0, xx1 = int(max(0, ey - r)), int(min(H, ey + r)), int(max(0, ex - r)), int(min(W, ex + r))
            d = np.sqrt((x[yy0:yy1, xx0:xx1] - ex) ** 2 + (y[yy0:yy1, xx0:xx1] - ey) ** 2)
            canvas[yy0:yy1, xx0:xx1] = np.maximum(canvas[yy0:yy1, xx0:xx1], (np.clip((r * 0.8 - d) / 2, 0, 1) * 0.9)[..., None])
        canvas = eye_glow(canvas, [(ex, ey, r)], min(kk, 1.0))   # eye_glow needs k <= 1
        if kk > 1: canvas = eye_glow(canvas, [(ex, ey, r)], kk - 1.0)
    paper = cv2.GaussianBlur(paper_overlay(W, H, seed=cov.get("seed", 3))[..., 0].astype(np.float32), (0, 0), 3)   # its fine grid would show as plaid in the bright eyes
    canvas *= (paper ** 0.6)[..., None]
    canvas = canvas * torn_mask(W, H, seed=5, inset=0.022)
    im = Image.fromarray((np.clip(canvas, 0, 1) * 255).astype(np.uint8))
    bottom = text(im, cov)
    if bottom > 1680:
        print(f"  warning: {cov['name']}: the title ends at y {bottom:.0f}, below the 3:4 crop (1680)")
    out = out_dir / f"qapaq-{cov['name']}.jpg"
    small = im.resize((1080, 1920), Image.LANCZOS); small.save(out, quality=95)
    print("cover", out)
    return small

if __name__ == "__main__":
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    ep = Path(sys.argv[1]).resolve(); out_dir = Path(sys.argv[2]); out_dir.mkdir(parents=True, exist_ok=True)
    covers = json.loads(ep.read_text())["post"]["covers"]
    want = sys.argv[3:]
    ims = [(c["name"], make(c, ep.parent, out_dir)) for c in covers if not want or c["name"] in want]
    if len(ims) > 1:
        tw = 540; sheet = Image.new("RGB", (len(ims) * (tw + 30) + 30, 960 + 120), (12, 12, 14)); d = ImageDraw.Draw(sheet)
        f = ImageFont.truetype(FONT, 46)
        for i, (n, im) in enumerate(ims):
            sheet.paste(im.resize((tw, 960), Image.LANCZOS), (30 + i * (tw + 30), 30))
            d.text((30 + i * (tw + 30) + tw / 2, 1030), f"{i + 1}. {n}", font=f, fill=WHITE, anchor="mm")
        sheet.save(out_dir / "qapaq-hamisi.jpg", quality=92); print("sheet", out_dir / "qapaq-hamisi.jpg")

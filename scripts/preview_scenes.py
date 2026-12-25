#!/usr/bin/env python3
"""The picture set of an episode, for Elcan to approve before the full video. Needs only Pillow and numpy.
usage: preview_scenes.py <episode.json> <out dir>
Every scene is shown as the video shows it (camera's middle position, pale tint, paper, torn frame) with its line as the
caption: <out>/sehne-NN.jpg and one sheet <out>/sehneler.jpg. An "entity" object is drawn with place_entity.py.
No motion, no TV effect: say so when you send it."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "scripts"))
from ink import paper_overlay, torn_mask
W, H = 720, 1280; EMBER, WHITE = (255, 122, 40), (245, 240, 232)
FONT = str(ROOT / "assets/fonts/CaveatBrush-Regular.ttf")
STOPS = np.array([0.0, 0.35, 0.65, 1.0]); COL = np.array([(0.07, 0.08, 0.10), (0.27, 0.31, 0.32), (0.55, 0.57, 0.50), (0.90, 0.85, 0.74)])
def pale(L, tint): return np.stack([np.interp(L, STOPS, COL[:, c]) * tint[c] for c in range(3)], 2)
ep = Path(sys.argv[1]).resolve(); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
e = json.loads(ep.read_text()); emph = {w.lower().strip(".,!?") for w in e.get("emphasis", [])}
paper, torn = paper_overlay(W, H, 3), torn_mask(W, H, 4)
def path(s):
    p = ep.parent / s
    return p if p.exists() else Path(str(p).replace("scenes_hd", "scenes"))
def caption(im, text, y):
    f = ImageFont.truetype(FONT, 58); d = ImageDraw.Draw(im); lines = [[]]
    for w in text.split():
        if d.textlength(" ".join(lines[-1] + [w]), font=f) > W * 0.82: lines.append([])
        lines[-1].append(w)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(sh); jobs = []
    for i, ln in enumerate(lines):
        x = (W - d.textlength(" ".join(ln), font=f)) / 2; yy = H * y + i * 64
        for w in ln:
            jobs.append((x, yy, w)); sd.text((x + 2, yy + 3), w, font=f, fill=(0, 0, 0, 255), stroke_width=5); x += d.textlength(w + " ", font=f)
    im.paste(Image.alpha_composite(im.convert("RGBA"), sh.filter(ImageFilter.GaussianBlur(5))).convert("RGB")); d = ImageDraw.Draw(im)
    for x, yy, w in jobs: d.text((x, yy), w, font=f, fill=EMBER if w.lower().strip(".,!?") in emph else WHITE)
def sun_out(img, o):
    """The moment the video ends on: the sun is out, the ground still lit (ink_render.sun_off)."""
    k = img.width / 768; m = Image.new("L", img.size, 0); ImageDraw.Draw(m).polygon([(x * k, y * k) for x, y in o["sky"]], fill=255)
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(1.5 * k))).astype(np.float32) / 255
    yy, xx = np.mgrid[0:img.height, 0:img.width]; d = np.hypot(xx - o["x"] * k, yy - o["y"] * k) / (o["r"] * k); disc = np.clip((1.05 - d) / .05, 0, 1)
    f = np.asarray(img.convert("L")).astype(np.float32) / 255 * (1 - (disc * .96 + (1 - disc) * .8) * m)
    f += np.exp(-((d - 1.07) / .045) ** 2) * .75 + np.clip(1 - (d - 1.05) / .9, 0, 1) ** 3 * (d > 1.05) * .22 * m
    return Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
def shot(img, cam, tint, spots, text, y):
    K = img.width / 768; z = (cam["z0"] + cam["z1"]) / 2; cx, cy = (cam["cx0"] + cam["cx1"]) / 2, (cam["cy0"] + cam["cy1"]) / 2
    s = max(W / img.width, H / img.height) * z; w, h = W / s, H / s
    x0 = min(max(0, cx * img.width - w / 2), img.width - w); y0 = min(max(0, cy * img.height - h / 2), img.height - h)
    im = img.convert("L").resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + w, y0 + h))
    f = pale(np.asarray(im).astype(np.float32) / 255, tint)
    yy, xx = np.mgrid[0:H, 0:W]
    for ex, ey, r in spots:
        dd = np.hypot(xx - (ex * K - x0) * s, yy - (ey * K - y0) * s); r = r * K * s
        f += np.exp(-(dd / (r * 2.6)) ** 2)[..., None] * np.array([0.9, 0.34, 0.08]) * 0.7
        c = np.clip((r - dd) / 2 + 0.5, 0, 1)[..., None]; f = f * (1 - c) + np.array([1.0, 0.70, 0.36]) * c
    vig = np.clip(1 - 0.75 * (((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.46) / (H * 0.6)) ** 2) ** 1.25, 0.08, 1)[..., None]
    im = Image.fromarray((np.clip(f * paper * vig * torn, 0, 1) * 255).astype(np.uint8)); caption(im, text, y); return im
C = e["character"]; rig = json.loads((ep.parent / C["rig"]).read_text()); words = lambda c: " ".join(w for w, _ in c)
pics = [shot(Image.open(ep.parent / C["image"]), dict(z0=2.0, z1=2.0, cx0=.47, cx1=.47, cy0=.235, cy1=.235), (.8, .84, .94), rig["eyes"], words(C["caption"]), 0.70)]
for sc in e["scenes"]:
    if sc.get("second_shot"): continue
    p, spots = path(sc["image"]), []
    for o in sc.get("objects", []):
        if o["kind"] == "ember_eyes": spots = o["spots"]
        if o["kind"] == "sun_off":
            t = Path(tempfile.mkdtemp()) / "s.png"; sun_out(Image.open(p), o).convert("RGB").save(t); p = t
        if o["kind"] == "entity" and not o.get("hide_word"):
            t = Path(tempfile.mkdtemp()) / "e.png"
            spots = json.loads(subprocess.run([sys.executable, str(ROOT / "scripts/place_entity.py"), str(ep.parent / C.get("image_hd", C["image"])), str(p), str(t),
                                               *map(str, o["foot"]), str(o["scale"])], check=True, capture_output=True, text=True).stdout); p = t
    pics.append(shot(Image.open(p), sc["camera"], sc.get("tint", (.8, .84, .94)), spots, words(sc["caption"]), sc.get("caption_y", 0.1)))
for i, p in enumerate(pics, 1): p.save(out / f"sehne-{i:02d}.jpg", quality=90)
c = 4; w, h = 480, 853; r = (len(pics) + c - 1) // c; S = Image.new("RGB", (c * w + (c + 1) * 12, r * h + (r + 1) * 12), (18, 18, 20))
for i, p in enumerate(pics): S.paste(p.resize((w, h), Image.LANCZOS), (12 + i % c * (w + 12), 12 + i // c * (h + 12)))
S.save(out / "sehneler.jpg", quality=88); print(len(pics), "scenes ->", out)

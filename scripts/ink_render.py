#!/usr/bin/env python3
"""Moving test v3 of the ink look.
- Opening: the whole figure for a moment, then a cane strikes the floor, the eyes ignite and the camera
  snaps to the head and upper body.
- The idea is shown over several moving pictures; in each, people breathe, turn, gesture (puppet warp).
- Serious, realistic motion; no cartoon props. No creaking sound.
usage: ink_test3.py <shots.json> <out.mp4>"""
import json, math, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ink import paper_overlay, torn_mask, place, Captions
from rig import figure_mask, clean_plate, Rig
from warp import Mover, Warper
from layers import SceneLayers, LAYER_KINDS
import sfx_dark as X

W, H, FPS = 1080, 1920, 30
spec = json.loads(Path(sys.argv[1]).read_text())
root = Path(sys.argv[1]).parent
out = Path(sys.argv[2])
rng = np.random.default_rng(31)

STOPS = [(0.00, (0.07, 0.08, 0.10)), (0.35, (0.27, 0.31, 0.32)), (0.65, (0.55, 0.57, 0.50)), (1.00, (0.90, 0.85, 0.74))]
def pale(rgb01, tint=(1, 1, 1)):
    L = rgb01.mean(axis=2)
    o = np.zeros_like(rgb01)
    for (a, ca), (b, cb) in zip(STOPS[:-1], STOPS[1:]):
        m = (L >= a) & (L <= b); k = ((L - a) / (b - a))[..., None]
        o = np.where(m[..., None], np.array(ca) * (1 - k) + np.array(cb) * k, o)
    return o * np.array(tint)

def ease(x): x = min(1.0, max(0.0, x)); return 1 - (1 - x) ** 3

# ---------------- character shot setup ----------------
C = spec["character"]
rigcfg = json.loads((root / C["rig"]).read_text())
char_bgr = cv2.imread(str(root / C["image"])); SH, SW = char_bgr.shape[:2]
char_rgb = cv2.cvtColor(char_bgr, cv2.COLOR_BGR2RGB)
mask = figure_mask(char_bgr, rigcfg["rect"], extra=rigcfg.get("extra"), hands=rigcfg.get("hands"))
plate_path = root / C.get("plate", "")
if C.get("plate") and plate_path.exists():
    plate = cv2.imread(str(plate_path))
else:
    plate = clean_plate(char_bgr, mask, extra_boxes=rigcfg.get("hands"))
KC = 1.0
if C.get("image_hd") and (root / C["image_hd"]).exists():
    # HD texture: the outline is found on the base picture, then everything is scaled up
    hd = cv2.imread(str(root / C["image_hd"])); KC = hd.shape[1] / SW
    mask = (cv2.resize(mask.astype(np.float32), (hd.shape[1], hd.shape[0]), interpolation=cv2.INTER_LINEAR) > 0.5).astype(np.uint8)
    char_bgr = hd; SH, SW = hd.shape[:2]; char_rgb = cv2.cvtColor(hd, cv2.COLOR_BGR2RGB)
    if C.get("plate_hd") and (root / C["plate_hd"]).exists():
        plate = cv2.imread(str(root / C["plate_hd"]))
    else:
        plate = cv2.resize(plate, (SW, SH), interpolation=cv2.INTER_LANCZOS4)
    def _sc(v): return [_sc(x) for x in v] if isinstance(v, list) else v * KC
    rigcfg["rect"] = _sc(rigcfg["rect"]); rigcfg["eyes"] = _sc(rigcfg["eyes"])
    for pt in rigcfg["parts"].values():
        pt["poly"] = _sc(pt["poly"]); pt["pivot"] = _sc(pt["pivot"])
plate01 = pale(cv2.cvtColor(plate, cv2.COLOR_BGR2RGB).astype(np.float32) / 255)
inkimg = np.repeat(char_rgb.astype(np.float32).mean(axis=2, keepdims=True) / 255, 3, 2) * np.array([0.92, 0.93, 0.97])
rig = Rig((inkimg * 255).astype(np.uint8), mask, rigcfg)
head_piv = tuple(rigcfg["parts"][rigcfg["head_part"]]["pivot"])

def eye_layer(k, head_angle, sh, sw, eyes, scale=1.0):
    lay = np.zeros((sh, sw, 3), np.float32)
    if k <= 0:
        return lay
    a = -math.radians(head_angle)
    for ex, ey, r in eyes:
        dx, dy = ex - head_piv[0], ey - head_piv[1]
        x = head_piv[0] + dx * math.cos(a) - dy * math.sin(a); y = head_piv[1] + dx * math.sin(a) + dy * math.cos(a)
        r = r * scale
        R = int(r * 15)
        y0, y1, x0, x1 = int(max(0, y - R)), int(min(sh, y + R)), int(max(0, x - R)), int(min(sw, x + R))
        yy, xx = np.mgrid[y0:y1, x0:x1]
        dd = np.sqrt((xx - x) ** 2 + (yy - y) ** 2)
        core = np.exp(-(dd / (r * 0.75)) ** 2)
        halo = np.exp(-(dd / (r * 2.4)) ** 2) * 0.7 + np.exp(-(dd / (r * 6.5)) ** 2) * 0.3
        lay[y0:y1, x0:x1] += (np.array([1.0, 0.62, 0.22]) * core[..., None] * 1.3 + np.array([1.0, 0.38, 0.08]) * halo[..., None]) * k
    return lay

noise = cv2.resize(rng.random((SH // 24, SW // 24)).astype(np.float32), (SW, SH * 2), interpolation=cv2.INTER_CUBIC)
noise = cv2.GaussianBlur(noise, (0, 0), 9); noise = (noise - noise.min()) / (noise.max() - noise.min())
near = cv2.GaussianBlur(cv2.dilate(mask, np.ones((int(31 * KC), int(31 * KC)), np.uint8)).astype(np.float32), (0, 0), 25 * KC)
feet = np.zeros((SH, SW), np.float32); feet[int(SH * 0.7):, :] = 1; feet = cv2.GaussianBlur(feet, (0, 0), 40)
def ink_smoke(t):
    off = int(t * 60) % SH
    return np.clip((noise[off:off + SH] - 0.45) * 2.2, 0, 1) * np.clip(near * 0.8 + feet * 0.6, 0, 1)

# ---------------- moving objects shared by all shots ----------------
K = 1.0   # pixel scale of the picture being drawn (1 for 768 px wide sources, 2 for 1536 px HD sources)

def make_dust(sw, sh, n=60):
    return [dict(x=rng.random() * sw, y=rng.random() * sh, r=rng.uniform(1, 3.2), vx=rng.normal(0, 5), vy=rng.uniform(-12, -3), ph=rng.random() * 6) for _ in range(n)]

def draw_dust(img, dust, t):
    d = ImageDraw.Draw(img); sw, sh = img.size
    for p in dust:
        x = (p["x"] + K * (p["vx"] * t + 8 * math.sin(t * 0.7 + p["ph"]))) % sw; y = (p["y"] + K * p["vy"] * t) % sh
        a = int(100 + 70 * math.sin(t * 2 + p["ph"])); r = p["r"] * K
        d.ellipse([x - r, y - r, x + r, y + r], fill=(235, 228, 210, a))

def bulb(img, t, px, py, L=150):
    d = ImageDraw.Draw(img); L = L * K
    ang = 0.2 * math.sin(t * 1.35); bx, by = px + L * math.sin(ang), py + L * math.cos(ang)
    d.line([(px, py), (bx, by)], fill=(15, 15, 17, 255), width=int(3 * K))
    d.rectangle([bx - 7 * K, by - 4 * K, bx + 7 * K, by + 8 * K], fill=(25, 25, 27, 255))
    flick = 0.85 + 0.15 * math.sin(t * 31) * math.sin(t * 7.3)
    glw = Image.new("RGBA", img.size, (0, 0, 0, 0)); g = ImageDraw.Draw(glw)
    g.ellipse([bx - 15 * K, by + 6 * K, bx + 15 * K, by + 40 * K], fill=(255, 236, 190, int(255 * flick)))
    halo = Image.new("RGBA", img.size, (0, 0, 0, 0)); h = ImageDraw.Draw(halo)
    h.ellipse([bx - 120 * K, by - 90 * K, bx + 120 * K, by + 150 * K], fill=(255, 220, 160, int(90 * flick)))
    img.alpha_composite(halo.filter(ImageFilter.GaussianBlur(45 * K))); img.alpha_composite(glw.filter(ImageFilter.GaussianBlur(3 * K)))
    return flick, by

def breath_puffs(img, t, x, y, period, start=0.0):
    """Visible breath leaving the nose: a soft pale cloud on every exhale."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    ph = ((t - start) % period) / period
    if ph > 0.45:
        k = (ph - 0.45) / 0.55
        for j in range(6):
            r = K * (10 + 46 * k + j * 4)
            px = x - K * (28 * k * (1 + j * 0.3) - 6 * math.sin(j + t * 3)); py = y - K * 78 * k * (0.6 + j * 0.15)
            a = int(95 * (1 - k) * (1 - j / 7))
            d.ellipse([px - r, py - r * 0.7, px + r, py + r * 0.7], fill=(240, 240, 245, a))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(9 * K)))

def tick_angle(sec, step):
    k = math.floor(sec); f = sec - k
    return step * (k + min(1.0, f / 0.07) + 0.12 * math.exp(-f / 0.05) * math.sin(f * 60))

def clock_hands(img, t, cx, cy, R, t_offset=0.0, start=(10, 8)):
    """Three working hands: the second hand ticks, the minute hand jumps with it, the hour hand creeps."""
    d = ImageDraw.Draw(img); sec = t + t_offset
    hh0, mm0 = start
    for length, width, ang in [(0.46, 7, (hh0 % 12) * 30 + mm0 * 0.5 + tick_angle(sec, 0.5)),
                               (0.74, 5, mm0 * 6 + tick_angle(sec, 6)),
                               (0.86, 2, tick_angle(sec, 6) * 1 + 90)]:
        a = math.radians(ang - 90)
        d.line([(cx - 0.14 * R * math.cos(a), cy - 0.14 * R * math.sin(a)), (cx + length * R * math.cos(a), cy + length * R * math.sin(a))],
               fill=(18, 18, 20, 255), width=max(1, int(width * K * 0.8)))
    d.ellipse([cx - 6 * K, cy - 6 * K, cx + 6 * K, cy + 6 * K], fill=(18, 18, 20, 255))

def erase_hands(im, cx, cy, R):
    """Remove the hands drawn in the picture so the working hands can replace them."""
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
    yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    inside = ((xx - cx) ** 2 + (yy - cy) ** 2) < (0.62 * R) ** 2
    hole = ((g < 110) & inside).astype(np.uint8) * 255
    hole = cv2.dilate(hole, np.ones((5, 5), np.uint8))
    return cv2.inpaint(im, hole, int(6 * K), cv2.INPAINT_TELEA)

def steam(img, t, x, y, h=170):
    """Thin steam rising from a cup."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for j in range(16):
        k = ((t * 0.35 + j / 16) % 1)
        px = x + K * (20 * math.sin(k * 7 + j + t) * k + (j % 3 - 1) * 8); py = y - h * k
        r = K * (9 + 28 * k)
        d.ellipse([px - r, py - r, px + r, py + r], fill=(245, 245, 248, int(130 * (1 - k) * min(1, k * 6))))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(8 * K)))

def glow(img, t, x, y, r=110, power=90, seed=0):
    """Flickering soft light of a lamp or a bulb."""
    fl = 0.8 + 0.2 * math.sin(t * 23 + seed) * math.sin(t * 5.1 + seed * 2)
    if (int(t * 7 + seed) % 23) == 0:
        fl *= 0.45
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 225, 170, int(power * fl)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(r * 0.45)))

def ember_eyes(img, t, eyes, at=0.6):
    """The entity's eyes in a scene: dark until `at`, then they light up ember orange and breathe slowly."""
    k = ease((t - at) / 0.5) * (0.88 + 0.12 * math.sin(t * 5))
    if k <= 0:
        return
    for x, y, r in eyes:
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        d.ellipse([x - 3.2 * r, y - 3.2 * r, x + 3.2 * r, y + 3.2 * r], fill=(255, 96, 24, int(150 * k)))
        img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(r * 1.6)))
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 176, 92, int(255 * k)))
        img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(max(1.0, r * 0.12))))

def scene_entity(img, t, foot, scale, eyes_at=0.6, tint=(0.80, 0.84, 0.92)):
    """The approved entity stands in a scene picture that was drawn without it (an empty hall, a doorway): the same rig
    as in the opening shot, so its head, arms and chest move on their own. foot: where it stands (scaled by the scene),
    scale: its size against rigs/k1/char.png. The eyes light up at `eyes_at` seconds."""
    twitch = 6 * math.exp(-((t - eyes_at - 0.25) / 0.07) ** 2)
    ang = {"head": 5 * math.sin(t * 1.5) + twitch, "torso": 1.0 * math.sin(t * 1.1), "arm_l": 3.5 * math.sin(t * 1.9 + 0.4),
           "arm_r": -3.5 * math.sin(t * 2.2 + 1.3) + 6 * math.exp(-((t - eyes_at - 0.7) / 0.4) ** 2), "leg_l": 0.0, "leg_r": 0.0}
    fig = rig.pose(ang, scales={"torso": (1 + 0.008 * math.sin(t * 2.2), 1 + 0.016 * math.sin(t * 2.2))})
    s = scale * K / KC; fx, fy = 372 * KC, 1145 * KC       # the middle of its feet on char.png
    fig = fig.resize((int(fig.width * s), int(fig.height * s)), Image.LANCZOS)
    px, py = int(foot[0] - fx * s), int(foot[1] - fy * s)
    a = fig.getchannel("A"); cut = a.crop((0, 0, fig.width, min(fig.height, int(fy * s) + 2)))
    sh = cut.transpose(Image.FLIP_TOP_BOTTOM).resize((cut.width, max(1, int(cut.height * 0.35)))).point(lambda v: int(v * 0.75))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); lay.paste((0, 0, 0, 255), (px, int(foot[1] - 4 * K)), sh)
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(3 * K)))
    f_ = np.asarray(fig).astype(np.float32) * np.array([*tint, 1.0]); fig = Image.fromarray(f_.astype(np.uint8), "RGBA")
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); lay.paste(fig, (px, py)); img.alpha_composite(lay)
    al = -math.radians(ang["head"]); spots = []
    for ex, ey, r in rigcfg["eyes"]:
        dx, dy = ex - head_piv[0], ey - head_piv[1]
        spots.append((px + s * (head_piv[0] + dx * math.cos(al) - dy * math.sin(al)), py + s * (head_piv[1] + dx * math.sin(al) + dy * math.cos(al)), r * s))
    if t < eyes_at:                                        # dark eyes until they ignite
        d = ImageDraw.Draw(img)
        for x, y, r in spots: d.ellipse([x - r * 1.15, y - r * 1.15, x + r * 1.15, y + r * 1.15], fill=(12, 13, 16, 255))
    ember_eyes(img, t, spots, eyes_at)

def lamp_off(img, t, x, y, r, at, power=120, dark=0.86):
    """A lamp glows until `at`, flickers once and goes out; the room stays almost black."""
    if t < at - 0.12 or at - 0.06 < t < at:
        glow(img, t, x, y, r, power)
        return
    k = dark if t >= at else 0.5
    img.alpha_composite(Image.new("RGBA", img.size, (4, 6, 12, int(255 * k))))

def spin_region(im, tt, o):
    """A round thing turns on its own axis, also when it is drawn at an angle (a galaxy, a film reel, a wheel): the ellipse is
    straightened to a circle, turned and laid back; its soft edge keeps the picture around it still.
    x, y centre; rx, ry half axes; tilt: angle of the long axis (degrees); speed: degrees a second; soft: edge share."""
    a = math.radians(o.get("tilt", 0.0)); th = math.radians(o.get("speed", 6.0) * tt)
    R = lambda q: np.array([[math.cos(q), -math.sin(q)], [math.sin(q), math.cos(q)]])
    A = R(a) @ np.diag([o["rx"], o["ry"]])                                   # unit circle -> ellipse in the picture
    M = A @ R(-th) @ np.linalg.inv(A); Ai = np.linalg.inv(A)
    rr = max(o["rx"], o["ry"]); H_, W_ = im.shape[:2]
    x0, x1, y0, y1 = int(max(0, o["x"] - rr)), int(min(W_, o["x"] + rr)), int(max(0, o["y"] - rr)), int(min(H_, o["y"] + rr))
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32); dx, dy = xx - o["x"], yy - o["y"]
    mx = (M[0, 0] * dx + M[0, 1] * dy + o["x"]).astype(np.float32); my = (M[1, 0] * dx + M[1, 1] * dy + o["y"]).astype(np.float32)
    d = np.sqrt((Ai[0, 0] * dx + Ai[0, 1] * dy) ** 2 + (Ai[1, 0] * dx + Ai[1, 1] * dy) ** 2)
    k = np.clip((1 - d) / o.get("soft", 0.12), 0, 1)[..., None]
    t_ = cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT).astype(np.float32)
    out = im.copy(); out[y0:y1, x0:x1] = (im[y0:y1, x0:x1] * (1 - k) + t_ * k).astype(np.uint8)
    return out

CLOUD = {}
def clouds(f, tt, o):
    """Dark ragged clouds drift over a bright moon or sky. box: where they are seen; speed: px a second; alpha: darkness."""
    x0, y0, x1, y1 = [int(v) for v in o["box"]]; y0, x0 = max(0, y0), max(0, x0); y1, x1 = min(f.shape[0], y1), min(f.shape[1], x1)
    h_, w_ = y1 - y0, x1 - x0; key = (id(o), h_, w_)
    if key not in CLOUD:
        r2 = np.random.default_rng(o.get("seed", 4)); n_ = np.zeros((h_, w_ * 3), np.float32)
        for c_, a_ in ((150, 1.0), (70, 0.5), (32, 0.25)):
            g_ = r2.random((max(2, int(h_ / (c_ * K * 0.45))), max(2, int(w_ * 3 / (c_ * K))))).astype(np.float32)
            n_ += a_ * cv2.resize(g_, (w_ * 3, h_), interpolation=cv2.INTER_CUBIC)
        n_ = (n_ - n_.min()) / (n_.max() - n_.min())
        ey = np.clip(np.minimum(np.arange(h_), h_ - 1 - np.arange(h_)) / (0.18 * h_), 0, 1)[:, None]
        CLOUD[key] = np.clip((n_ - 0.52) * 5, 0, 1) * ey
    off = int((o.get("start", 0) * w_ + tt * o.get("speed", 40) * K) % (w_ * 2))
    a = (CLOUD[key][:, off:off + w_] * o.get("alpha", 0.8))[..., None]
    f = f.copy(); f[y0:y1, x0:x1] = f[y0:y1, x0:x1] * (1 - a) + np.array([0.10, 0.11, 0.14]) * a
    return f

def poly_mask(shape, poly, soft=1.5):
    m = np.zeros(shape[:2], np.uint8); cv2.fillPoly(m, [np.array(poly, np.int32)], 255)
    return cv2.GaussianBlur(m, (0, 0), max(0.6, soft * K)).astype(np.float32) / 255

def sun_off(f, tt, o):
    """The sun goes out at `at` and the sky turns black, while the ground stays lit: its light is still on the way.
    x, y, r: the sun's disc; sky: polygon of the sky (everything outside it keeps its light)."""
    k = ease((tt - o.get("at", 1.2)) / 0.35)
    if k <= 0: return f
    if "_m" not in o: o["_m"] = poly_mask(f.shape, o["sky"])
    yy, xx = np.mgrid[0:f.shape[0], 0:f.shape[1]].astype(np.float32)
    d = np.sqrt((xx - o["x"]) ** 2 + (yy - o["y"]) ** 2) / o["r"]; disc = np.clip((1.05 - d) / 0.05, 0, 1)
    m = (disc * 0.96 + (1 - disc) * 0.80) * o["_m"] * k
    ring = np.exp(-((d - 1.07) / 0.045) ** 2) * 0.75 + np.clip(1.0 - (d - 1.05) / 0.9, 0, 1) ** 3 * (d > 1.05) * 0.22
    return f * (1 - m[..., None]) + (ring * k * (0.85 + 0.15 * math.sin(tt * 9)))[..., None] * np.array([0.88, 0.82, 0.70])

def ripple(im, tt, o):
    """Water: only the surface inside `box` shimmers sideways, stronger towards the viewer; what stands in it (`keep` polygon) stays."""
    x0, y0, x1, y1 = [int(v) for v in o["box"]]; H_, W_ = im.shape[:2]; y1, x1 = min(H_, y1), min(W_, x1)
    if "_m" not in o:
        m = np.ones((H_, W_), np.float32)
        if o.get("area"): m = poly_mask(im.shape, o["area"], 4)
        if o.get("keep"): m = m * (1 - cv2.dilate(poly_mask(im.shape, o["keep"], 3), np.ones((int(9 * K) | 1,) * 2, np.uint8)))
        o["_m"] = m[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32); u = np.clip((yy - y0) / (y1 - y0), 0, 1)
    dx = (np.sin(yy / (7 * K) + tt * 3.1) + 0.6 * np.sin(yy / (3.1 * K) - tt * 4.3 + xx / (90 * K))) * o.get("amp", 3.0) * K * (0.3 + 0.7 * u) * np.clip(u / 0.05, 0, 1) * o["_m"]
    out = im.copy(); out[y0:y1, x0:x1] = cv2.remap(im, xx + dx.astype(np.float32), yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    return out

def lid_warp(im, o, c):
    """One big eye close up: the real upper lid, skin and lashes, slides down over the eyeball (a drawn grey lid would look false
    this near). crease: the fold above the lid, upper / lower: the two lid lines; the skin between crease and upper line stretches."""
    if c <= 0.005: return im
    L = lambda n: np.array(sorted(o[n]), np.float32)
    cr, up, lo = L("crease"), L("upper"), L("lower"); x0, x1 = int(max(0, up[0, 0])), int(min(im.shape[1], up[-1, 0]))
    xs = np.arange(x0, x1, dtype=np.float32); yc = np.interp(xs, cr[:, 0], cr[:, 1]); yu = np.interp(xs, up[:, 0], up[:, 1]); yl = np.interp(xs, lo[:, 0], lo[:, 1])
    ye = yu + np.maximum(0, yl - yu) * c; Y0, Y1 = int(yc.min()) - 2, int(max(yl.max(), yu.max())) + 4
    yy = np.arange(Y0, Y1, dtype=np.float32)[:, None] * np.ones((1, len(xs)), np.float32); xx = np.ones_like(yy) * xs[None]
    sy = np.where((yy > yc) & (yy < ye), yc + (yy - yc) * (yu - yc) / np.maximum(ye - yc, 1), yy).astype(np.float32)
    w = cv2.remap(im, xx, sy, cv2.INTER_LINEAR).astype(np.float32)
    sh = np.clip(1 - (yy - ye) / (16 * K), 0, 1) * (yy >= ye) * (yy < yl) * min(1.0, c * 4) * 0.55      # the lid's shadow on the eyeball
    on = np.clip((yy - yc) / np.maximum(ye - yc, 1), 0, 1) * (yy < ye) * c * 0.16                         # a lowered lid is a little darker
    out = im.copy(); out[Y0:Y1, x0:x1] = np.clip(w * (1 - np.maximum(sh, on))[..., None], 0, 255).astype(np.uint8)
    return out

def glint(img, tt, o):
    """A band of light slides across a mirror's glass (an ellipse x, y, rx, ry) once every `period` seconds."""
    u = ((tt - o.get("start", 0)) % o.get("period", 3.2)) / 1.5
    if not 0 <= u <= 1: return
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).ellipse([o["x"] - o["rx"], o["y"] - o["ry"], o["x"] + o["rx"], o["y"] + o["ry"]], fill=255)
    b = Image.new("L", img.size, 0); d = ImageDraw.Draw(b); c = o["x"] - 2.2 * o["rx"] + 4.4 * o["rx"] * u; s_ = 0.9 * o["rx"]
    for off, w_, a in ((0, 0.34, 105), (0.55, 0.10, 80)):
        q = c - off * o["rx"]; ww = w_ * o["rx"]
        d.polygon([(q - ww + s_, o["y"] - o["ry"]), (q + ww + s_, o["y"] - o["ry"]), (q + ww - s_, o["y"] + o["ry"]), (q - ww - s_, o["y"] + o["ry"])], fill=a)
    b = np.asarray(b.filter(ImageFilter.GaussianBlur(7 * K))).astype(np.float32) * np.asarray(m.filter(ImageFilter.GaussianBlur(2 * K))).astype(np.float32) / 255
    lay = Image.new("RGBA", img.size, (240, 244, 255, 0)); lay.putalpha(Image.fromarray(b.astype(np.uint8))); img.alpha_composite(lay)

def flame(img, tt, o):
    """A living candle flame drawn over the still one: x, y = the wick, h = height."""
    x, y, h = o["x"], o["y"], o["h"] * (1 + 0.07 * math.sin(tt * 11) * math.sin(tt * 4.7))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)      # hide the drawn flame first
    d.ellipse([x - 0.42 * h, y - 0.95 * h, x + 0.42 * h, y - 0.02 * h], fill=(34, 36, 42, 255)); img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(0.10 * h)))
    sw_ = 0.16 * math.sin(tt * 2.3) + 0.07 * math.sin(tt * 7.1)
    for f_, col, bl in ((1.0, (255, 214, 150, 225), 0.035), (0.68, (255, 247, 226, 255), 0.02)):
        L_, R_ = [], []
        for j in range(25):
            k = j / 24; w_ = 0.21 * h * f_ * math.sin(math.pi * min(1, k ** 0.62)) ** 1.1 * (1 - 0.25 * k); cx = x + sw_ * h * f_ * k * k
            L_.append((cx - w_, y - h * f_ * k)); R_.append((cx + w_, y - h * f_ * k))
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); ImageDraw.Draw(lay).polygon(L_ + R_[::-1], fill=col); img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(bl * h)))
    ImageDraw.Draw(img).line([x, y, x + 0.03 * h, y - 0.16 * h], fill=(20, 18, 18, 255), width=max(1, int(1.6 * K)))

def photons(img, tt, o):
    """Light on its way: bright specks fly in a narrow beam from `from` to `to` (a pupil) and vanish there."""
    r2 = np.random.default_rng(o.get("seed", 3)); (x0, y0), (x1, y1) = o["from"], o["to"]; dx, dy = x1 - x0, y1 - y0; n_ = math.hypot(dx, dy)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay); w_ = o.get("width", 46) * K
    d.polygon([(x0 - dy / n_ * w_, y0 + dx / n_ * w_), (x0 + dy / n_ * w_, y0 - dx / n_ * w_), (x1, y1)], fill=(255, 244, 214, 58))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(10 * K)))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for _ in range(o.get("n", 34)):
        k = (tt * o.get("speed", 0.42) * r2.uniform(0.8, 1.25) + r2.random()) % 1; off = r2.uniform(-0.8, 0.8) * w_ * (1 - k)
        x, y = x0 + dx * k - dy / n_ * off, y0 + dy * k + dx / n_ * off; r = r2.uniform(1.6, 3.6) * K; a = int(255 * min(1, k * 6) * min(1, (1 - k) * 7)); t_ = 0.035
        d.line([x, y, x - dx * t_, y - dy * t_], fill=(255, 238, 200, a // 2), width=max(1, int(r))); d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 232, a))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(0.8 * K)))

def twinkle(img, tt, o):
    """Stars flicker: small bright points inside the box, each with its own rhythm."""
    r2 = np.random.default_rng(o.get("seed", 1)); x0, y0, x1, y1 = o["box"]; lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for _ in range(o.get("n", 40)):
        x, y, r, w_, p_ = r2.uniform(x0, x1), r2.uniform(y0, y1), r2.uniform(1.0, 2.4) * K, r2.uniform(2, 6), r2.random() * 6
        b = max(0.0, math.sin(tt * w_ + p_)) ** 2
        if b < 0.05: continue
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 235, int(255 * b)))
        if r > 1.8 * K: d.line([x - 5 * r * b, y, x + 5 * r * b, y], fill=(255, 250, 235, int(120 * b))); d.line([x, y - 5 * r * b, x, y + 5 * r * b], fill=(255, 250, 235, int(120 * b)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(0.5 * K)))

def sparks(img, t, box, n=26, seed=0):
    """Small sparks running along nerves: bright dots that travel and fade."""
    d = ImageDraw.Draw(img); r2 = np.random.default_rng(seed); x0, y0, x1, y1 = box
    for j in range(n):
        sx, sy = r2.uniform(x0, x1), r2.uniform(y0, y1); ang = r2.uniform(0, 2 * math.pi); sp = K * r2.uniform(25, 70)
        k = (t * r2.uniform(0.4, 0.9) + r2.random()) % 1
        px = sx + math.cos(ang) * sp * k * 3 + 6 * K * math.sin(k * 9 + j); py = sy + math.sin(ang) * sp * k * 3
        a = int(230 * math.sin(math.pi * k)); r = 2.2 * K
        d.ellipse([px - r * 3, py - r * 3, px + r * 3, py + r * 3], fill=(255, 190, 120, a // 5))
        d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 240, 210, a))

def vessel_mask(im, box):
    """Dark thin lines inside the box: the vessels and nerves of an anatomical drawing."""
    x0, y0, x1, y1 = [int(v) for v in box]
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype(np.float32)
    loc = cv2.GaussianBlur(g, (0, 0), 6 * K)
    m = np.clip((loc - g - 12) / 30, 0, 1)
    out = np.zeros_like(m); out[y0:y1, x0:x1] = m[y0:y1, x0:x1]
    return out

def blood(f, t, vm, flow=(0.0, -1.0), lam=70, speed=1.6, bpm=66):
    """Blood pulsing through the vessels: red waves travel along the lines with each heartbeat."""
    H_, W_ = vm.shape
    yy, xx = np.mgrid[0:H_, 0:W_].astype(np.float32)
    ph = (xx * flow[0] + yy * flow[1]) / (lam * K) - t * speed
    wave = (0.5 + 0.5 * np.sin(2 * np.pi * ph)) ** 3
    beat = 0.55 + 0.45 * math.exp(-((t * bpm / 60) % 1) / 0.18)
    a = np.clip(vm * wave * beat * 1.15, 0, 1)[..., None]
    red = np.array([0.78, 0.08, 0.07], np.float32)
    return f * (1 - a) + red * a

SIL = None
def wall_shadow(img, t, cx, top, height, grow_at=0.4, alpha=0.62):
    """The entity's shadow creeping up a wall: it grows, sways and leans in. Made from the entity's own outline."""
    global SIL
    if SIL is None:
        ys, xs = np.nonzero(mask > 0)
        m = (mask[ys.min():ys.max(), xs.min():xs.max()] > 0).astype(np.float32)
        SIL = cv2.GaussianBlur(m, (0, 0), 5)
    g = ease((t - grow_at) / 1.6)
    if g <= 0:
        return
    hh = int(height * (0.75 + 0.25 * g)); ww = int(SIL.shape[1] * hh / SIL.shape[0])
    sil = cv2.resize(SIL, (ww, hh))
    sk = 0.06 * math.sin(t * 0.8) + 0.05 * g
    M = np.float32([[1, sk, -sk * hh * 0.5], [0, 1, 0]])
    sil = cv2.warpAffine(sil, M, (ww, hh))
    sw, sh = img.size
    lay = np.zeros((sh, sw), np.float32)
    x0 = int(cx - ww / 2); y0 = int(top + height - hh)
    xa, ya = max(0, x0), max(0, y0); xb, yb = min(sw, x0 + ww), min(sh, y0 + hh)
    lay[ya:yb, xa:xb] = sil[ya - y0:yb - y0, xa - x0:xb - x0]
    a = (lay * alpha * g * 255).astype(np.uint8)
    L = Image.fromarray(np.dstack([np.full_like(a, 8), np.full_like(a, 8), np.full_like(a, 12), a]), "RGBA")
    img.alpha_composite(L)

def moving_shadows(img, t, speed=0.25, seed=0):
    """Shadows of bare branches drifting across the picture (moonlight through a window)."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay); sw, sh = img.size
    r2 = np.random.default_rng(seed)
    base_x = -sw * 0.3 + (t * speed * sw) % (sw * 1.6)
    for b in range(5):
        x0 = base_x + K * (b * 90 + 30 * math.sin(t * 0.8 + b)); y0 = r2.uniform(0, sh)
        pts = [(x0, y0)]
        for s_ in range(8):
            pts.append((pts[-1][0] + K * r2.uniform(20, 60), pts[-1][1] + K * (r2.uniform(-60, 60) + 6 * math.sin(t * 1.3 + s_))))
        d.line(pts, fill=(0, 0, 0, 110), width=int(K * r2.uniform(6, 16)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(14 * K)))

def lid_prep(im, eyes):
    """Skin tone for each closing lid, taken from the light skin around that eye.
    eyes: [{"upper": [[x,y],..], "lower": [[x,y],..]}, ..] the two lid lines of the eye opening, corner to corner."""
    g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY); tones = []
    for e in eyes:
        pts = np.array(e["upper"] + e["lower"], np.float32)
        x0, y0 = pts.min(0); x1, y1 = pts.max(0); w, h = x1 - x0, y1 - y0
        X0, X1, Y0, Y1 = int(x0 - w), int(x1 + w), int(y0 - h), int(y1 + h)
        patch = im[Y0:Y1, X0:X1].reshape(-1, 3).astype(np.float32); pg = g[Y0:Y1, X0:X1].reshape(-1)
        lit = patch[pg >= np.percentile(pg, 75)].mean(0) * 0.74          # a lid is in shadow: darker than the lit skin
        avg = patch.mean(0) * 0.85                                        # the average shading around the eye, ink lines included
        tones.append(np.clip(np.minimum(lit, avg), 85, 165))              # a mid-grey lid: never paper-white (reads as an eye with no pupil), never a black hole
    return tones

def lids(im, tones, eyes, c):
    """The upper lid closes over the eye opening only: skin tone inside the opening down to the lid edge,
    a crisp ink lash line on the edge, and two short creases when squeezed. Nothing outside the eye changes."""
    if c <= 0.01:
        return im
    out = im.copy()
    for e, tone in zip(eyes, tones):
        up = np.array(e["upper"], np.float32); lo = np.array(e["lower"], np.float32)
        up = up[np.argsort(up[:, 0])]; lo = lo[np.argsort(lo[:, 0])]
        x0 = int(min(up[:, 0].min(), lo[:, 0].min())) - 2; x1 = int(max(up[:, 0].max(), lo[:, 0].max())) + 3
        y0 = int(min(up[:, 1].min(), lo[:, 1].min()) - 14 * K); y1 = int(max(up[:, 1].max(), lo[:, 1].max()) + 6 * K)
        xs = np.arange(x0, x1, dtype=np.float32)
        yu = np.interp(xs, up[:, 0], up[:, 1]); yl = np.interp(xs, lo[:, 0], lo[:, 1])
        span = np.clip((xs - xs.min()) / max(1, xs.max() - xs.min()), 0, 1); mid = np.sin(np.pi * span)
        yl_in = np.maximum(yl - 1.0 * K, yu)                   # stay just inside the lower lid line
        edge = yu + (yl_in - yu) * c
        yy = np.arange(y0, y1, dtype=np.float32)[:, None]
        cover = np.clip((edge[None] - yy) / (1.2 * K) + 0.5, 0, 1) * np.clip((yy - (yu[None] - 1.5 * K)) / (1.2 * K), 0, 1)
        depth = np.clip((yy - yu[None]) / np.maximum(edge[None] - yu[None], 1), 0, 1)
        lid = tone[None, None, :] * (1 - 0.38 * depth[..., None])
        reg = out[y0:y1, x0:x1].astype(np.float32)
        reg = reg * (1 - cover[..., None]) + lid * cover[..., None]
        for dpos, alpha_ in ((0.33, 0.22), (0.62, 0.3)):      # two thin ink strokes give the lid the drawing's hatching
            yh = yu + (edge - yu) * dpos
            hl = np.clip(1 - np.abs(yy - yh[None]) / (0.7 * K), 0, 1) * (np.abs(span - 0.5) < 0.38)[None] * cover
            reg = reg * (1 - alpha_ * hl[..., None])
        w = (1.0 + 1.4 * c) * K * (0.3 + 0.7 * mid)[None]     # lash line: thick in the middle, thin at the corners
        lash = np.clip(1 - np.abs(yy - edge[None]) / w, 0, 1) * min(1.0, c * 1.8)
        reg = reg * (1 - 0.9 * lash[..., None]) + 10 * lash[..., None]
        if c > 0.7:                                            # short lashes along the closed lid
            for j in range(4, len(xs) - 4, max(3, int(5 * K))):
                L_ = (2.5 + 2.5 * mid[j]) * K * min(1, (c - 0.7) / 0.3)
                cv2.line(reg, (j, int(edge[j] - y0)), (int(j - 0.4 * L_), int(edge[j] - y0 + L_)), (25, 25, 25), max(1, int(0.8 * K)), cv2.LINE_AA)
        if c > 0.85:                                           # squeezed: two short creases above the lid line
            k_ = (c - 0.85) / 0.15
            for off, part in ((5.0, 0.7), (9.0, 0.45)):
                yc = yu - off * K * (0.6 + 0.4 * mid)
                cr = np.clip(1 - np.abs(yy - yc[None]) / (0.9 * K), 0, 1) * (np.abs(span - 0.5) < part / 2)[None]
                reg = reg * (1 - 0.55 * k_ * cr[..., None])
        out[y0:y1, x0:x1] = np.clip(reg, 0, 255).astype(np.uint8)
    return out

# ---------------- scenes with puppet-warp movers ----------------
GEOM = {"upper", "lower", "crease", "poly", "ellipse", "pivot", "x", "y", "r", "h", "top", "height", "box", "feather", "spots", "foot", "rx", "ry", "sky", "keep", "area", "from", "to"}
def scaled(d, k):
    """Coordinates in a scene file are written for a 768 px wide picture; scale them to the real picture."""
    if isinstance(d, dict):
        return {a: (scaled_num(v, k) if a in GEOM else scaled(v, k)) for a, v in d.items()}
    if isinstance(d, list):
        return [scaled(v, k) for v in d]
    return d
def scaled_num(v, k):
    if isinstance(v, list):
        return [scaled_num(x, k) for x in v]
    return v * k if isinstance(v, (int, float)) else v

scenes = []
for sc0 in spec["scenes"]:
    im = cv2.cvtColor(cv2.imread(str(root / sc0["image"])), cv2.COLOR_BGR2RGB)
    sh_, sw_ = im.shape[:2]; ks = sw_ / sc0.get("base_width", 768)
    sc = dict(sc0); sc["movers"] = scaled(sc0.get("movers", {}), ks); sc["objects"] = scaled(sc0.get("objects", []), ks)
    K = ks
    vms = {}
    for j, o in enumerate(sc["objects"]):
        if o["kind"] == "clock":
            im = erase_hands(im, o["x"], o["y"], o["r"])
        if o["kind"] == "blood":
            vms[j] = vessel_mask(im, o["box"])
        if o["kind"] == "eyelids":
            o["_skin"] = lid_prep(im, o["eyes"])
    movers = {}; layers = None
    if sc0.get("layers", True) and any(m["kind"] in LAYER_KINDS for m in sc0.get("movers", {}).values()):
        # every moving part is cut out on its own layer; the background behind it stays perfectly still
        base_path = root / sc0.get("image_base", sc0["image"].replace("scenes_hd", "scenes"))
        base = cv2.cvtColor(cv2.imread(str(base_path)), cv2.COLOR_BGR2RGB)
        layers = SceneLayers(base, im, sc0["movers"], ks, sc0.get("fill", "both"))
    else:
        for name, m in sc["movers"].items():
            movers[name] = Mover("x", sh_, sw_, feather=m.get("feather", 18 * ks), poly=m.get("poly"), ellipse=m.get("ellipse"), pivot=tuple(m["pivot"]))
    scenes.append(dict(sc=sc, img=im, k=ks, vms=vms, movers=movers, layers=layers, warper=Warper(sh_, sw_), dust=make_dust(sw_, sh_)))
K = 1.0

def blink_curve(tt, times, close=0.10, hold=0.38, opn=0.22):
    c = 0.0
    for b in times:
        u = tt - b
        if 0 <= u < close: c = max(c, ease(u / close))
        elif close <= u < close + hold: c = 1.0
        elif close + hold <= u < close + hold + opn: c = max(c, 1 - ease((u - close - hold) / opn))
    return c

def scene_moves(sc, movers, tt0, k=1.0):
    """Clearly visible but realistic motions per mover kind, driven by time."""
    out = []
    for name, m in sc.get("movers", {}).items():
        kind = m["kind"]; mv = movers.get(name); ph = m.get("phase", 0.0); amp = m.get("amp", 1.0)
        tt = tt0 - m.get("delay", 0.0)         # a mirror image that follows the man a moment later
        if kind == "breathe":                  # chest/blanket rises and falls
            b = math.sin(2 * math.pi * tt / m.get("period", 3.4) + ph)
            out.append((name, mv, {"sx": 1 + 0.010 * amp * b, "sy": 1 + 0.032 * amp * b}))
        elif kind == "head_turn":              # slow drift + one deliberate turn
            turn = m.get("turn_deg", 5) * ease((tt - m.get("turn_at", 1.2)) / 0.9)
            out.append((name, mv, {"rot": 2.2 * amp * math.sin(tt * 0.9 + ph) + turn}))
        elif kind == "gesture":                # an arm jabs or lifts a few times
            jab = sum(math.exp(-((tt - s_) / 0.18) ** 2) for s_ in m.get("beats", [0.6, 1.6, 2.4]))
            out.append((name, mv, {"rot": amp * (2.5 * math.sin(tt * 1.3 + ph) + m.get("beat_deg", 4) * jab)}))
        elif kind == "sway":
            out.append((name, mv, {"rot": amp * 2.5 * math.sin(tt * m.get("speed", 1.1) + ph)}))
        elif kind == "tremble":                # a nervous shake: a trembling chin, a buzzing microphone
            out.append((name, mv, {"rot": amp * (0.55 * math.sin(tt * 34 + ph) * (0.5 + 0.5 * math.sin(tt * 2.6 + ph)) + 0.9 * math.sin(tt * 1.4 + ph))}))
        elif kind == "curtain":
            out.append((name, mv, {"wave": (amp * 7 * k * math.sin(tt * 0.9 + ph), 260 * k, tt * 1.7 + ph, "x")}))
        elif kind == "fingers":
            out.append((name, mv, {"rot": amp * 5 * math.sin(tt * 3.1 + ph) * (0.4 + 0.6 * abs(math.sin(tt * 0.7)))}))
        elif kind == "blink":                  # eyes squeeze shut and open again
            c = blink_curve(tt, m.get("times", [0.9]))
            out.append((name, mv, {"sy": 1 - 0.88 * c, "sx": 1 + 0.06 * c}))
    return out

# ---------------- sound ----------------
T = spec["duration"]
cane_t = spec["cane_at"]
n = int(T * X.SR)
mix = X.drone(n) * X.db(-11)
hiss = np.zeros(n)                 # whispers and TV hiss: they step aside completely while the entity speaks
X.put(hiss, X.whispers(T), 0.0, -19)
X.put(mix, X.dread_rumble(5.5, 0.9), cane_t - 0.9, 0)
X.put(hiss, X.tv_static(T), 0.0, -27)
for tc in [cane_t] + [s_["t0"] for s_ in spec["scenes"]]:
    X.put(mix, X.tv_static(0.35), tc - 0.05, -13)
for s in spec["scenes"]:
    X.put(hiss, X.riser(0.6), s["t0"] - 0.6, -15)
    X.put(mix, X.sub_hit(2.5, 55, 26), s["t0"], -10)
    for kind, at, g in s.get("sounds", []):
        snd = {"breath": lambda: X.breath(2.6), "heartbeat": lambda: X.heartbeat(4, 56), "scrape": lambda: X.scrape(1.2),
               "ticks": lambda: X.clock_ticks(s["t1"] - s["t0"] - at, 0.0), "whispers": lambda: X.whispers(s["t1"] - s["t0"] - at)}[kind]()
        X.put(hiss if kind in ("breath", "whispers", "scrape") else mix, snd, s["t0"] + at, g)   # airy sounds duck under the voice
X.put(mix, X.dread_rumble(4.0, 0.5), spec["end_at"] - 0.45, -5)
if spec.get("voice"):
    # the entity's voice on top; the bed ducks under it so every word stays clear
    vo, vsr = sf.read(str(root / spec["voice"]["file"]), always_2d=True)   # voice D is stereo (its spread is wide)
    if vsr != X.SR:
        vo = np.stack([np.interp(np.arange(int(len(vo) * X.SR / vsr)) / X.SR, np.arange(len(vo)) / vsr, vo[:, c]) for c in range(vo.shape[1])], 1)
    vl = np.zeros(n); vr = np.zeros(n)
    X.put(vl, vo[:, 0], spec["voice"].get("at", 0.0), spec["voice"].get("gain", 0))
    X.put(vr, vo[:, -1], spec["voice"].get("at", 0.0), spec["voice"].get("gain", 0))
    vbuf = (vl + vr) / 2
    env = X.lp(np.abs(vbuf), 6); env = np.clip(env / (env.max() + 1e-9) * 4, 0, 1)
    env2 = np.clip(X.lp(env, 3) * 1.3, 0, 1)
    bed = mix * (1 - 0.84 * env) + hiss * (1 - 0.96 * env2)                   # the voice sits clearly on top of the atmosphere
    mixL, mixR = bed + vl * 1.6, bed * 0.97 + vr * 1.6
else:
    mixL, mixR = mix + hiss, (mix + hiss) * 0.97
fade = np.ones(n); fade[-int(0.5 * X.SR):] = np.linspace(1, 0, int(0.5 * X.SR)) ** 2
peak = max(np.abs(mixL).max(), np.abs(mixR).max()) + 1e-9
mixL, mixR = mixL * fade / peak * 0.85, mixR * fade / peak * 0.85
wav = out.with_suffix(".wav"); sf.write(str(wav), np.stack([mixL, mixR], 1).astype(np.float32), X.SR)

# ---------------- picture ----------------
paper = paper_overlay(W, H, 3); tmask = torn_mask(W, H, 4)
yy, xx = np.mgrid[0:H, 0:W]
vig = np.clip(1 - 0.75 * ((((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.46) / (H * 0.6)) ** 2)) ** 1.25, 0.08, 1)[..., None]
caps = Captions(W, H)
ROWS = np.arange(SH, dtype=np.float32)[:, None]
dust0 = make_dust(SW, SH)

ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-r", str(FPS), "-i", "-", "-i", str(wav), "-vf", "noise=alls=9:allf=t+u,format=yuv420p",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "19", "-maxrate", "9000k", "-bufsize", "18000k", "-preset", "slow", "-c:a", "aac", "-b:a", "192k",
                       "-af", "loudnorm=I=-14:TP=-1.5", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
CUTS = [cane_t] + [s_["t0"] for s_ in spec["scenes"]]
CUTS += [s_["t0"] + o_["show"] for s_ in spec["scenes"] for o_ in s_.get("objects", []) if o_.get("show")]   # the entity jumps nearer: a TV glitch hides it
SCAN = (1 - 0.10 * ((np.arange(H) % 3) == 0)).astype(np.float32)[:, None, None]
YS = np.arange(H, dtype=np.float32)[:, None, None]
glitch_until = -1.0

def tv_fx(g, t, i):
    """Broken-TV look: static, scan lines, a rolling bar, colour fringes, torn lines and jumps on cuts."""
    global glitch_until
    b = max([max(0.0, 1 - abs(t - c) / 0.22) for c in CUTS] + [0.0])
    if t > glitch_until and rng.random() < 0.012:
        glitch_until = t + rng.uniform(0.05, 0.16)
    if t < glitch_until:
        b = max(b, 0.6)
    st = rng.random((H // 3, W // 3)).astype(np.float32)
    st = cv2.resize(st, (W, H), interpolation=cv2.INTER_NEAREST)[..., None]
    a = 0.17 + 0.30 * b
    g = g * (1 - a) + st * a * (0.55 + 0.45 * g.mean(axis=2, keepdims=True))
    g = g * SCAN
    pos = (t * 260) % (H + 400) - 200
    g = g + 0.045 * np.exp(-((YS - pos) / 90) ** 2)
    sh = int(2 + 10 * b)
    g[..., 0] = np.roll(g[..., 0], sh, axis=1); g[..., 2] = np.roll(g[..., 2], -sh, axis=1)
    if b > 0.05:
        for _ in range(int(3 + 9 * b)):
            y0 = int(rng.integers(0, H - 60)); hh = int(rng.integers(6, 60))
            g[y0:y0 + hh] = np.roll(g[y0:y0 + hh], int(rng.normal(0, 60 * b)), axis=1)
        if b > 0.75:
            g = np.roll(g, int(rng.normal(0, 40 * b)), axis=0)
    elif rng.random() < 0.08:
        y0 = int(rng.integers(0, H - 20)); g[y0:y0 + 14] = np.roll(g[y0:y0 + 14], int(rng.integers(-18, 18)), axis=1)
    return g * (0.96 + 0.06 * rng.random())

END = spec["end_at"]; BLUR_LEN = spec.get("blur_len", 1.5); BL0 = END - BLUR_LEN
def _end_eyes():
    lay = np.zeros((H, W, 3), np.float32); yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for ex in (0.36, 0.64):
        dd = np.sqrt((xx - W * ex) ** 2 + (yy - H * 0.40) ** 2); r = 0.06 * W
        core = np.exp(-(dd / (r * 0.8)) ** 2); halo = np.exp(-(dd / (r * 2.2)) ** 2) * 0.7 + np.exp(-(dd / (r * 6)) ** 2) * 0.3
        lay += np.array([1.0, 0.45, 0.2]) * core[..., None] * 1.2 + np.array([0.95, 0.12, 0.04]) * halo[..., None]
    return lay
END_EYES = _end_eyes()
jit = (0, 0, 0)
first_scene_t = spec["scenes"][0]["t0"]
# optional: re-render only some time ranges (env RANGES="a-b,c-d"); each range goes to <out>.partN.mp4
import os
RANGES = [tuple(float(x) for x in r.split("-")) for r in os.environ.get("RANGES", "").split(",") if r]
parts = {}
# optional: only single frames as pictures (env STILLS="4.2,7.9"), to check edges and motion without a render: <out>-<t>.jpg
STILLS = {int(round(float(x) * FPS)): x for x in os.environ.get("STILLS", "").split(",") if x}
if RANGES or STILLS:
    ff.stdin.close(); ff.wait()
for i in range(int(T * FPS)):
    if RANGES:
        tr = i / FPS
        ri = next((k for k, (a_, b_) in enumerate(RANGES) if a_ <= tr < b_), None)
        if ri is None:
            continue
    if STILLS and i not in STILLS:
        continue
    t = i / FPS
    if i % 3 == 0 or STILLS:
        jit = (rng.normal(0, 1.2), rng.normal(0, 1.2), rng.normal(0, 0.12))
    words = []
    if t < first_scene_t:
        ending = False
        K = KC
        bg = Image.fromarray((plate01 * 255).astype(np.uint8)).convert("RGBA")
        flick, by = bulb(bg, t, 382 * KC, -10 * KC)
        twitch = 7 * math.exp(-((t - 2.9) / 0.06) ** 2)
        ang = {"head": 4 * math.sin(t * 1.7) + 1.5 * math.sin(t * 4.1) + twitch, "torso": 1.0 * math.sin(t * 1.1),
               "arm_l": 3 * math.sin(t * 2.1 + 0.4) - 1.5 * math.sin(t * 0.7),
               "arm_r": -2.5 * math.sin(t * 2.6 + 1.3) + 7 * math.exp(-((t - 3.6) / 0.45) ** 2),
               "leg_l": 0.8 * math.sin(t * 1.3), "leg_r": -0.8 * math.sin(t * 1.3 + 0.8)}
        breathe = 1 + 0.016 * math.sin(t * 2.2)
        bg.alpha_composite(rig.pose(ang, scales={"torso": (1 + 0.008 * math.sin(t * 2.2), breathe)}))
        draw_dust(bg, dust0, t)
        f = np.asarray(bg.convert("RGB")).astype(np.float32) / 255
        sm = ink_smoke(t)[..., None]; f = f * (1 - 0.7 * sm) + 0.03 * sm
        if i % 2 == 0:
            f = f * (0.82 + 0.25 * flick * np.exp(-(((ROWS - by) / (700.0 * KC)) ** 2)))[..., None]
        k = 0.0 if t < cane_t else min(1.0, (t - cane_t) / 0.06) * (0.88 + 0.12 * math.sin(t * 9))
        f = np.clip(f + eye_layer(k, ang["head"], SH, SW, rigcfg["eyes"]), 0, 1)
        if ending:
            # back to darkness: only the eyes remain
            e = min(1.0, (t - spec["end_at"]) / 0.12)
            f = f * (1 - e) + eye_layer(1.0, ang["head"], SH, SW, rigcfg["eyes"]) * np.array([1.0, 0.5, 0.35]) * e
        src = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
        # camera: whole figure, then a snap to head and upper body on the strike
        snap = ease((t - cane_t) / 0.14) if t >= cane_t else 0.0
        z = 1.0 + 1.05 * snap + 0.12 * max(0.0, t - cane_t) / 4
        cy = 0.46 + (0.235 - 0.46) * snap
        shake = (rng.normal(0, 9), rng.normal(0, 9)) if cane_t <= t < cane_t + 0.22 else (0, 0)
        frame = place(src, W, H, z, 0.47, cy, jit[0] + shake[0], jit[1] + shake[1], jit[2])
        if not ending:
            words, caps.y = C["caption"], 0.70
    else:
        S = next(s for s in reversed(scenes) if t >= s["sc"]["t0"])
        sc = S["sc"]; tt = t - sc["t0"]; dur = sc["t1"] - sc["t0"]
        K = S["k"]
        base = S["img"]
        for o in sc["objects"]:
            if o["kind"] == "eyelids":
                base = lids(base, o["_skin"], o["eyes"], blink_curve(tt, o.get("times", [0.9])))
        if S["layers"] is not None:
            img = S["layers"].compose({n: p_ for n, _mv, p_ in scene_moves(sc, S["movers"], tt, K)})
            for o in sc["objects"]:
                if o["kind"] == "eyelids":
                    img = lids(img, o["_skin"], o["eyes"], blink_curve(tt, o.get("times", [0.9])))
        else:
            img = S["warper"].warp(base, [(mv, p_) for _n, mv, p_ in scene_moves(sc, S["movers"], tt, K)])
        for o in sc["objects"]:
            if o["kind"] == "spin": img = spin_region(img, tt, o)
            if o["kind"] == "ripple": img = ripple(img, tt, o)
            if o["kind"] == "lid_warp": img = lid_warp(img, o, blink_curve(tt, o.get("times", [1.0]), 0.14, 0.16, 0.30))
        f = pale(img.astype(np.float32) / 255, tuple(sc.get("tint", (0.8, 0.84, 0.94))))
        for o in sc["objects"]:
            if o["kind"] == "clouds": f = clouds(f, tt, o)
            if o["kind"] == "sun_off": f = sun_off(f, tt, o)
        for j, vm in S["vms"].items():
            o = sc["objects"][j]
            f = blood(f, tt, vm, tuple(o.get("flow", (0.0, -1.0))), o.get("lam", 70), o.get("speed", 1.6), o.get("bpm", 66))
        pil = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        for obj in sc.get("objects", []):
            if obj["kind"] == "breath":
                breath_puffs(pil, tt, obj["x"], obj["y"], obj.get("period", 3.4), obj.get("start", 0.4))
            elif obj["kind"] == "branch_shadows":
                moving_shadows(pil, tt, obj.get("speed", 0.2), obj.get("seed", 0))
            elif obj["kind"] == "clock":
                clock_hands(pil, tt, obj["x"], obj["y"], obj["r"], obj.get("t_offset", 0), tuple(obj.get("start", (10, 8))))
            elif obj["kind"] == "steam":
                steam(pil, tt, obj["x"], obj["y"], obj.get("h", 170))
            elif obj["kind"] == "glow":
                glow(pil, tt, obj["x"], obj["y"], obj.get("r", 110), obj.get("power", 90), obj.get("seed", 0))
            elif obj["kind"] == "ember_eyes":
                ember_eyes(pil, tt, obj["spots"], obj.get("at", 0.6))
            elif obj["kind"] == "entity":
                if obj.get("show", -9) <= tt < obj.get("hide", 1e9):   # two of them, one after the other: it was far, now it stands near
                    scene_entity(pil, tt, obj["foot"], obj["scale"], obj.get("at", 0.6))
            elif obj["kind"] == "lamp_off":
                lamp_off(pil, tt, obj["x"], obj["y"], obj["r"], obj.get("at", 1.2), obj.get("power", 120), obj.get("dark", 0.86))
            elif obj["kind"] == "glint":
                glint(pil, tt, obj)
            elif obj["kind"] == "flame":
                flame(pil, tt, obj)
            elif obj["kind"] == "photons":
                photons(pil, tt, obj)
            elif obj["kind"] == "twinkle":
                twinkle(pil, tt, obj)
            elif obj["kind"] == "sparks":
                sparks(pil, tt, obj["box"], obj.get("n", 26), obj.get("seed", 0))
            elif obj["kind"] == "wall_shadow":
                wall_shadow(pil, tt, obj["x"], obj["top"], obj["height"], obj.get("grow_at", 0.4), obj.get("alpha", 0.62))
        draw_dust(pil, S["dust"], tt)
        f = np.asarray(pil.convert("RGB")).astype(np.float32) / 255
        if i % 2 == 0:
            f = f * (0.93 + 0.08 * rng.random())
        cam = sc["camera"]; u = tt / dur
        z = cam["z0"] + (cam["z1"] - cam["z0"]) * u
        cx = cam["cx0"] + (cam["cx1"] - cam["cx0"]) * u; cy = cam["cy0"] + (cam["cy1"] - cam["cy0"]) * u
        shake = (rng.normal(0, 6), rng.normal(0, 6)) if tt < 0.15 else (0, 0)
        frame = place(Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)), W, H, z, cx, cy, jit[0] + shake[0], jit[1] + shake[1], jit[2])
        words, caps.y = sc["caption"], sc.get("caption_y", 0.12)
    g = np.asarray(frame).astype(np.float32) / 255
    # ending: the last picture slowly blurs and darkens, then only the two red eyes come up
    kb = ease((t - BL0) / BLUR_LEN) if t >= BL0 else 0.0
    if kb > 0:
        g = cv2.GaussianBlur(g, (0, 0), 1 + 30 * kb) * (1 - 0.96 * kb)
    g = g * paper * vig * tmask
    ke = ease((t - (END - 0.1)) / 1.0) if t >= END - 0.1 else 0.0   # the eyes come only once the picture is dark
    if ke > 0:
        g = g + END_EYES * ke * (0.9 + 0.1 * math.sin(t * 9))
    g = tv_fx(g, t, i)
    if t > T - 0.4:
        g *= max(0.0, (T - t) / 0.4)
    img = Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    if words and t < BL0 + 0.5:
        caps.draw(img, [(w, a) for w, a in words], t, emph={e.lower().strip(".,!?") for e in spec.get("emphasis", [])})
    if STILLS:
        img.convert("RGB").save(f"{out.with_suffix('')}-{STILLS[i]}.jpg", quality=92); continue
    if RANGES:
        if ri not in parts:
            parts[ri] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12", "-preset", "fast", "-pix_fmt", "yuv420p",
                                          str(out.with_suffix(f".part{ri}.mp4"))], stdin=subprocess.PIPE)
        parts[ri].stdin.write(img.convert("RGB").tobytes())
    else:
        ff.stdin.write(img.convert("RGB").tobytes())
    if i % 60 == 0:
        print("frame", i, flush=True)
if STILLS:
    print("stills done", out); sys.exit(0)
if RANGES:
    for pp in parts.values():
        pp.stdin.close(); pp.wait()
    print("parts done", out); sys.exit(0)
ff.stdin.close(); ff.wait(); wav.unlink()
# hard check: size, yuv420p, loudness; a failed check stops here
chk = subprocess.run([sys.executable, str(Path(__file__).parent / "check.py"), str(out)])
if chk.returncode != 0:
    sys.exit("check failed: see the report above")
print("ok", out)

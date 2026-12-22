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
near = cv2.GaussianBlur(cv2.dilate(mask, np.ones((31, 31), np.uint8)).astype(np.float32), (0, 0), 25)
feet = np.zeros((SH, SW), np.float32); feet[int(SH * 0.7):, :] = 1; feet = cv2.GaussianBlur(feet, (0, 0), 40)
def ink_smoke(t):
    off = int(t * 60) % SH
    return np.clip((noise[off:off + SH] - 0.45) * 2.2, 0, 1) * np.clip(near * 0.8 + feet * 0.6, 0, 1)

# ---------------- moving objects shared by all shots ----------------
def make_dust(sw, sh, n=60):
    return [dict(x=rng.random() * sw, y=rng.random() * sh, r=rng.uniform(1, 3.2), vx=rng.normal(0, 5), vy=rng.uniform(-12, -3), ph=rng.random() * 6) for _ in range(n)]

def draw_dust(img, dust, t):
    d = ImageDraw.Draw(img); sw, sh = img.size
    for p in dust:
        x = (p["x"] + p["vx"] * t + 8 * math.sin(t * 0.7 + p["ph"])) % sw; y = (p["y"] + p["vy"] * t) % sh
        a = int(100 + 70 * math.sin(t * 2 + p["ph"]))
        d.ellipse([x - p["r"], y - p["r"], x + p["r"], y + p["r"]], fill=(235, 228, 210, a))

def bulb(img, t, px, py, L=150):
    d = ImageDraw.Draw(img)
    ang = 0.2 * math.sin(t * 1.35); bx, by = px + L * math.sin(ang), py + L * math.cos(ang)
    d.line([(px, py), (bx, by)], fill=(15, 15, 17, 255), width=3)
    d.rectangle([bx - 7, by - 4, bx + 7, by + 8], fill=(25, 25, 27, 255))
    flick = 0.85 + 0.15 * math.sin(t * 31) * math.sin(t * 7.3)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse([bx - 15, by + 6, bx + 15, by + 40], fill=(255, 236, 190, int(255 * flick)))
    halo = Image.new("RGBA", img.size, (0, 0, 0, 0)); h = ImageDraw.Draw(halo)
    h.ellipse([bx - 120, by - 90, bx + 120, by + 150], fill=(255, 220, 160, int(90 * flick)))
    img.alpha_composite(halo.filter(ImageFilter.GaussianBlur(45))); img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(3)))
    return flick, by

def breath_puffs(img, t, x, y, period, start=0.0):
    """Visible breath leaving the nose: a soft pale cloud on every exhale."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    ph = ((t - start) % period) / period
    if ph > 0.45:
        k = (ph - 0.45) / 0.55
        for j in range(6):
            r = 8 + 40 * k + j * 4
            px = x - 25 * k * (1 + j * 0.3) + 6 * math.sin(j + t * 3); py = y - 70 * k * (0.6 + j * 0.15)
            a = int(70 * (1 - k) * (1 - j / 7))
            d.ellipse([px - r, py - r * 0.7, px + r, py + r * 0.7], fill=(240, 240, 245, a))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(9)))

def clock_hand(img, t, cx, cy, R, t_offset=0.0):
    """A ticking second hand: jumps 6 degrees each second with a small overshoot."""
    d = ImageDraw.Draw(img); sec = t + t_offset
    k = math.floor(sec); f = sec - k
    a = math.radians(6 * (k + min(1.0, f / 0.08) + 0.15 * math.exp(-f / 0.05) * math.sin(f * 60)) - 90)
    d.line([(cx - 0.18 * R * math.cos(a), cy - 0.18 * R * math.sin(a)), (cx + R * math.cos(a), cy + R * math.sin(a))],
           fill=(20, 20, 22, 255), width=3)
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(20, 20, 22, 255))

def steam(img, t, x, y, h=170):
    """Thin steam rising from a cup."""
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for j in range(14):
        k = ((t * 0.35 + j / 14) % 1)
        px = x + 18 * math.sin(k * 7 + j + t) * k + (j % 3 - 1) * 8; py = y - h * k
        r = 8 + 26 * k
        d.ellipse([px - r, py - r, px + r, py + r], fill=(245, 245, 248, int(115 * (1 - k) * min(1, k * 6))))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(8)))

def glow(img, t, x, y, r=110, power=90, seed=0):
    """Flickering soft light of a lamp or a bulb."""
    fl = 0.8 + 0.2 * math.sin(t * 23 + seed) * math.sin(t * 5.1 + seed * 2)
    if (int(t * 7 + seed) % 23) == 0:
        fl *= 0.45
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 225, 170, int(power * fl)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(r * 0.45)))

def sparks(img, t, box, n=26, seed=0):
    """Small sparks running along nerves: bright dots that travel and fade."""
    d = ImageDraw.Draw(img); r2 = np.random.default_rng(seed); x0, y0, x1, y1 = box
    for j in range(n):
        sx, sy = r2.uniform(x0, x1), r2.uniform(y0, y1); ang = r2.uniform(0, 2 * math.pi); sp = r2.uniform(25, 70)
        k = (t * r2.uniform(0.4, 0.9) + r2.random()) % 1
        px = sx + math.cos(ang) * sp * k * 3 + 6 * math.sin(k * 9 + j); py = sy + math.sin(ang) * sp * k * 3
        a = int(230 * math.sin(math.pi * k)); r = 2.2
        d.ellipse([px - r * 3, py - r * 3, px + r * 3, py + r * 3], fill=(255, 190, 120, a // 5))
        d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 240, 210, a))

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
        x0 = base_x + b * 90 + 30 * math.sin(t * 0.8 + b); y0 = r2.uniform(0, sh)
        pts = [(x0, y0)]
        for s in range(8):
            pts.append((pts[-1][0] + r2.uniform(20, 60), pts[-1][1] + r2.uniform(-60, 60) + 6 * math.sin(t * 1.3 + s)))
        d.line(pts, fill=(0, 0, 0, 110), width=int(r2.uniform(6, 16)))
    img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(14)))

# ---------------- scenes with puppet-warp movers ----------------
scenes = []
for sc in spec["scenes"]:
    im = cv2.cvtColor(cv2.imread(str(root / sc["image"])), cv2.COLOR_BGR2RGB)
    sh_, sw_ = im.shape[:2]
    movers = {}
    for name, m in sc.get("movers", {}).items():
        movers[name] = Mover("x", sh_, sw_, feather=m.get("feather", 18), poly=m.get("poly"), ellipse=m.get("ellipse"), pivot=tuple(m["pivot"]))
    scenes.append(dict(sc=sc, img=im, movers=movers, warper=Warper(sh_, sw_), dust=make_dust(sw_, sh_)))

def scene_moves(sc, movers, tt):
    """Realistic, small motions per mover kind, driven by time."""
    out = []
    for name, m in sc.get("movers", {}).items():
        kind = m["kind"]; mv = movers[name]; ph = m.get("phase", 0.0); amp = m.get("amp", 1.0)
        if kind == "breathe":                  # chest/blanket rises and falls
            b = math.sin(2 * math.pi * tt / m.get("period", 3.4) + ph)
            out.append((mv, {"sx": 1 + 0.006 * amp * b, "sy": 1 + 0.018 * amp * b}))
        elif kind == "head_turn":              # slow drift + one deliberate turn
            turn = m.get("turn_deg", 5) * ease((tt - m.get("turn_at", 1.2)) / 0.9)
            out.append((mv, {"rot": 1.2 * amp * math.sin(tt * 0.9 + ph) + turn}))
        elif kind == "gesture":                # an arm jabs or lifts a few times
            jab = sum(math.exp(-((tt - s) / 0.18) ** 2) for s in m.get("beats", [0.6, 1.6, 2.4]))
            out.append((mv, {"rot": amp * (1.5 * math.sin(tt * 1.3 + ph) + m.get("beat_deg", 4) * jab)}))
        elif kind == "sway":
            out.append((mv, {"rot": amp * 1.5 * math.sin(tt * m.get("speed", 1.1) + ph)}))
        elif kind == "curtain":
            out.append((mv, {"wave": (amp * 6 * math.sin(tt * 0.9 + ph), 260, tt * 1.7 + ph, "x")}))
        elif kind == "fingers":
            out.append((mv, {"rot": amp * 2.5 * math.sin(tt * 3.1 + ph) * math.sin(tt * 0.7)}))
    return out

# ---------------- sound ----------------
T = spec["duration"]
cane_t = spec["cane_at"]
n = int(T * X.SR)
mix = X.drone(n) * X.db(-11)
X.put(mix, X.whispers(T), 0.0, -19)
X.put(mix, X.dread_rumble(5.5, 0.9), cane_t - 0.9, 0)
X.put(mix, X.tv_static(T), 0.0, -27)
for tc in [cane_t] + [s_["t0"] for s_ in spec["scenes"]]:
    X.put(mix, X.tv_static(0.35), tc - 0.05, -13)
for s in spec["scenes"]:
    X.put(mix, X.riser(0.6), s["t0"] - 0.6, -15)
    X.put(mix, X.sub_hit(2.5, 55, 26), s["t0"], -10)
    for kind, at, g in s.get("sounds", []):
        snd = {"breath": lambda: X.breath(2.6), "heartbeat": lambda: X.heartbeat(4, 56), "scrape": lambda: X.scrape(1.2),
               "ticks": lambda: X.clock_ticks(s["t1"] - s["t0"] - at, 0.0), "whispers": lambda: X.whispers(s["t1"] - s["t0"] - at)}[kind]()
        X.put(mix, snd, s["t0"] + at, g)
X.put(mix, X.dread_rumble(4.0, 0.5), spec["end_at"] - 0.45, -5)
fade = np.ones(n); fade[-int(0.5 * X.SR):] = np.linspace(1, 0, int(0.5 * X.SR)) ** 2
mix = X.norm(mix * fade, 0.85)
wav = out.with_suffix(".wav"); sf.write(str(wav), np.stack([mix, mix * 0.97], 1).astype(np.float32), X.SR)

# ---------------- picture ----------------
paper = paper_overlay(W, H, 3); tmask = torn_mask(W, H, 4)
yy, xx = np.mgrid[0:H, 0:W]
vig = np.clip(1 - 0.75 * ((((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.46) / (H * 0.6)) ** 2)) ** 1.25, 0.08, 1)[..., None]
caps = Captions(W, H)
ROWS = np.arange(SH, dtype=np.float32)[:, None]
dust0 = make_dust(SW, SH)

ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-r", str(FPS), "-i", "-", "-i", str(wav), "-vf", "noise=alls=9:allf=t+u,format=yuv420p",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "23", "-maxrate", "6000k", "-bufsize", "12000k", "-preset", "slow", "-c:a", "aac", "-b:a", "192k",
                       "-af", "loudnorm=I=-14:TP=-1.5", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
CUTS = [cane_t] + [s_["t0"] for s_ in spec["scenes"]] + [spec["end_at"]]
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

jit = (0, 0, 0)
first_scene_t = spec["scenes"][0]["t0"]
for i in range(int(T * FPS)):
    t = i / FPS
    if i % 3 == 0:
        jit = (rng.normal(0, 1.2), rng.normal(0, 1.2), rng.normal(0, 0.12))
    words = []
    if t < first_scene_t or t >= spec["end_at"]:
        ending = t >= spec["end_at"]
        bg = Image.fromarray((plate01 * 255).astype(np.uint8)).convert("RGBA")
        flick, by = bulb(bg, t, 382, -10)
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
            f = f * (0.82 + 0.25 * flick * np.exp(-(((ROWS - by) / 700.0) ** 2)))[..., None]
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
        img = S["warper"].warp(S["img"], scene_moves(sc, S["movers"], tt))
        f = pale(img.astype(np.float32) / 255, tuple(sc.get("tint", (0.8, 0.84, 0.94))))
        pil = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        for obj in sc.get("objects", []):
            if obj["kind"] == "breath":
                breath_puffs(pil, tt, obj["x"], obj["y"], obj.get("period", 3.4), obj.get("start", 0.4))
            elif obj["kind"] == "branch_shadows":
                moving_shadows(pil, tt, obj.get("speed", 0.2), obj.get("seed", 0))
            elif obj["kind"] == "clock_hand":
                clock_hand(pil, tt, obj["x"], obj["y"], obj["r"], obj.get("t_offset", 0))
            elif obj["kind"] == "steam":
                steam(pil, tt, obj["x"], obj["y"], obj.get("h", 170))
            elif obj["kind"] == "glow":
                glow(pil, tt, obj["x"], obj["y"], obj.get("r", 110), obj.get("power", 90), obj.get("seed", 0))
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
    g = g * paper * vig * tmask
    g = tv_fx(g, t, i)
    if t > T - 0.4:
        g *= max(0.0, (T - t) / 0.4)
    img = Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    if words:
        caps.draw(img, [(w, a) for w, a in words], t, emph={e.lower().strip(".,!?") for e in spec.get("emphasis", [])})
    ff.stdin.write(img.convert("RGB").tobytes())
    if i % 60 == 0:
        print("frame", i, flush=True)
ff.stdin.close(); ff.wait(); wav.unlink()
# hard check: size, yuv420p, loudness; a failed check stops here
chk = subprocess.run([sys.executable, str(Path(__file__).parent / "check.py"), str(out)])
if chk.returncode != 0:
    sys.exit("check failed: see the report above")
print("ok", out)

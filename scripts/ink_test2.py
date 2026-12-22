#!/usr/bin/env python3
"""Moving test v2 of the ink look: pale colours, a cut-out rig that moves each limb, moving objects in
every shot, darker sound, stronger vignette.
usage: ink_test2.py <rig.json> <char.png> <scene.png> <out.mp4>"""
import json, math, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ink import paper_overlay, torn_mask, place, Captions
from rig import figure_mask, clean_plate, Rig
import sfx_dark as X

W, H, FPS = 1080, 1920, 30
cfg = json.loads(Path(sys.argv[1]).read_text())
char_bgr = cv2.imread(sys.argv[2]); char_rgb = cv2.cvtColor(char_bgr, cv2.COLOR_BGR2RGB)
scene = Image.open(sys.argv[3]).convert("RGB")
out = Path(sys.argv[4])
SH, SW = char_rgb.shape[:2]
T1, T = 5.4, 10.5
rng = np.random.default_rng(21)

# ---------- pale palette: gradient map from luminance ---------------------------------------
STOPS = [(0.00, (0.07, 0.08, 0.10)), (0.35, (0.27, 0.31, 0.32)), (0.65, (0.55, 0.57, 0.50)), (1.00, (0.90, 0.85, 0.74))]
def pale(rgb01):
    L = rgb01.mean(axis=2)
    out = np.zeros_like(rgb01)
    for (a, ca), (b, cb) in zip(STOPS[:-1], STOPS[1:]):
        m = (L >= a) & (L <= b)
        k = ((L - a) / (b - a))[..., None]
        out = np.where(m[..., None], np.array(ca) * (1 - k) + np.array(cb) * k, out)
    return out

# ---------- character: mask, clean background plate, rig -----------------------------------
mask = figure_mask(char_bgr, cfg["rect"], extra=cfg.get("extra"), hands=cfg.get("hands"))
plate = clean_plate(char_bgr, mask)
plate01 = pale(cv2.cvtColor(plate, cv2.COLOR_BGR2RGB).astype(np.float32) / 255)
ink = (char_rgb.astype(np.float32) / 255)
ink = np.repeat(ink.mean(axis=2, keepdims=True), 3, 2) * np.array([0.92, 0.93, 0.97])   # cold ink
rig = Rig((ink * 255).astype(np.uint8), mask, cfg)
scene01 = pale(np.asarray(scene).astype(np.float32) / 255) * np.array([0.78, 0.82, 0.92])   # night

# scrolling noise texture for ink smoke
noise = cv2.resize(rng.random((SH // 24, SW // 24)).astype(np.float32), (SW, SH * 2), interpolation=cv2.INTER_CUBIC)
noise = cv2.GaussianBlur(noise, (0, 0), 9)
noise = (noise - noise.min()) / (noise.max() - noise.min())

def ink_smoke(t):
    off = int(t * 60) % SH
    n = noise[off:off + SH]
    near = cv2.GaussianBlur(cv2.dilate(mask, np.ones((31, 31), np.uint8)).astype(np.float32), (0, 0), 25)
    feet = np.zeros((SH, SW), np.float32); feet[950:, :] = 1; feet = cv2.GaussianBlur(feet, (0, 0), 40)
    return np.clip((n - 0.45) * 2.2, 0, 1) * np.clip(near * 0.8 + feet * 0.6, 0, 1)

# ---------- moving objects -----------------------------------------------------------------
dust = [dict(x=rng.random() * SW, y=rng.random() * SH, r=rng.uniform(1, 3.5), vx=rng.normal(0, 6), vy=rng.uniform(-14, -3),
             ph=rng.random() * 6) for _ in range(70)]
moths = [dict(cx=380, cy=110, rx=70, ry=40, w=rng.uniform(1.6, 2.4), ph=rng.random() * 6) for _ in range(2)]

def draw_objects(img, t, bulb_pos):
    d = ImageDraw.Draw(img)
    for p in dust:
        x = (p["x"] + p["vx"] * t + 8 * math.sin(t * 0.7 + p["ph"])) % SW
        y = (p["y"] + p["vy"] * t) % SH
        a = int(110 + 80 * math.sin(t * 2 + p["ph"]))
        d.ellipse([x - p["r"], y - p["r"], x + p["r"], y + p["r"]], fill=(235, 228, 210, a))
    bx, by = bulb_pos
    for m in moths:
        x = bx + m["rx"] * math.sin(t * m["w"] + m["ph"]) + 15 * math.sin(t * 7.1 + m["ph"])
        y = by + 30 + m["ry"] * math.sin(t * m["w"] * 1.7 + m["ph"])
        flap = abs(math.sin(t * 38 + m["ph"]))
        for s in (-1, 1):
            d.polygon([(x, y), (x + s * 11, y - 7 * flap - 2), (x + s * 9, y + 5)], fill=(20, 20, 22, 230))

def bulb(img, t):
    """A bare bulb on a wire swinging at the top of the corridor; returns its position and light."""
    d = ImageDraw.Draw(img)
    ang = 0.22 * math.sin(t * 1.35)
    px, py, L = 382, -10, 150
    bx, by = px + L * math.sin(ang), py + L * math.cos(ang)
    d.line([(px, py), (bx, by)], fill=(15, 15, 17, 255), width=3)
    d.rectangle([bx - 7, by - 4, bx + 7, by + 8], fill=(25, 25, 27, 255))
    flick = 0.85 + 0.15 * math.sin(t * 31) * math.sin(t * 7.3)
    if 2.9 < t < 3.05:
        flick = 0.15                                          # the light dies for a blink
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse([bx - 15, by + 6, bx + 15, by + 40], fill=(255, 236, 190, int(255 * flick)))
    glow = glow.filter(ImageFilter.GaussianBlur(3))
    halo = Image.new("RGBA", img.size, (0, 0, 0, 0)); h = ImageDraw.Draw(halo)
    h.ellipse([bx - 120, by - 90, bx + 120, by + 150], fill=(255, 220, 160, int(90 * flick)))
    halo = halo.filter(ImageFilter.GaussianBlur(45))
    img.alpha_composite(halo); img.alpha_composite(glow)
    return (bx, by + 22), flick, ang

def eye_layer(t, k, head_angle, head_piv):
    """Additive ember glow at the eyes, following the head's rotation."""
    lay = np.zeros((SH, SW, 3), np.float32)
    if k <= 0:
        return lay
    a = -math.radians(head_angle)
    yy, xx = np.mgrid[0:SH, 0:SW]
    for ex, ey, r in cfg["eyes"]:
        dx, dy = ex - head_piv[0], ey - head_piv[1]
        x = head_piv[0] + dx * math.cos(a) - dy * math.sin(a)
        y = head_piv[1] + dx * math.sin(a) + dy * math.cos(a)
        y0, y1, x0, x1 = int(y - 140), int(y + 140), int(x - 140), int(x + 140)
        sub_y, sub_x = yy[y0:y1, x0:x1], xx[y0:y1, x0:x1]
        dd = np.sqrt((sub_x - x) ** 2 + (sub_y - y) ** 2)
        core = np.exp(-(dd / (r * 0.75)) ** 2)
        halo = np.exp(-(dd / (r * 2.4)) ** 2) * 0.7 + np.exp(-(dd / (r * 6.5)) ** 2) * 0.3
        lay[y0:y1, x0:x1] += (np.array([1.0, 0.62, 0.22])[None, None] * core[..., None] * 1.3 +
                             np.array([1.0, 0.38, 0.08])[None, None] * halo[..., None]) * k
    return lay

# ---------- sound ----------------------------------------------------------------------------
n = int(T * X.SR)
mix = X.drone(n) * X.db(-10)
X.put(mix, X.whispers(T1 + 0.5), 0.0, -17)
X.put(mix, X.riser(0.7), -0.1, -14)
X.put(mix, X.sub_hit(3.5), 0.6, -2)
X.put(mix, X.scrape(1.2), 0.62, -16)
X.put(mix, X.breath(2.6), 1.6, -13)
X.put(mix, X.creak(1.4, 95), 3.0, -12)
X.put(mix, X.riser(0.9), T1 - 0.9, -12)
X.put(mix, X.sub_hit(3.0, 60, 22), T1, -3)
X.put(mix, X.heartbeat(4, 58), T1 + 0.9, -4)
X.put(mix, X.creak(1.6, 130), T1 + 3.2, -14)
X.put(mix, X.whispers(3.0), T1 + 1.5, -20)
fade = np.ones(n); fade[-int(0.7 * X.SR):] = np.linspace(1, 0, int(0.7 * X.SR)) ** 2
mix = X.norm(mix * fade, 0.85)
wav = out.with_suffix(".wav"); sf.write(str(wav), np.stack([mix, mix * 0.97], 1).astype(np.float32), X.SR)

# ---------- picture --------------------------------------------------------------------------
paper = paper_overlay(W, H, 3)
tmask = torn_mask(W, H, 4)
yy, xx = np.mgrid[0:H, 0:W]
vig = np.clip(1 - 0.75 * ((((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H * 0.46) / (H * 0.6)) ** 2)) ** 1.25, 0.08, 1)[..., None]
caps = Captions(W, H)
cap1 = [("Bunu", 1.0), ("sənə", 1.35), ("heç", 1.7), ("kim", 1.95), ("deməyəcək.", 2.3)]
cap2 = [("Gecələr", 5.9), ("başında", 6.35), ("qurduğun", 6.85), ("söhbətlər...", 7.5)]
head_piv = tuple(cfg["parts"][cfg["head_part"]]["pivot"])
ROWS = np.arange(SH, dtype=np.float32)[:, None]

ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-r", str(FPS), "-i", "-", "-i", str(wav), "-vf", "noise=alls=9:allf=t+u,format=yuv420p",
                       "-c:v", "libx264", "-crf", "21", "-preset", "slow", "-c:a", "aac", "-b:a", "192k",
                       "-af", "loudnorm=I=-14:TP=-1.5", "-shortest", "-movflags", "+faststart", str(out)],
                      stdin=subprocess.PIPE)
jit = (0, 0, 0)
for i in range(int(T * FPS)):
    t = i / FPS
    if i % 3 == 0:
        jit = (rng.normal(0, 1.4), rng.normal(0, 1.4), rng.normal(0, 0.15))
    if t < T1:
        bg = Image.fromarray((plate01 * 255).astype(np.uint8)).convert("RGBA")
        (bx, by), flick, swing = bulb(bg, t)
        # each limb moves on its own
        twitch = 9 * math.exp(-((t - 3.6) / 0.06) ** 2)          # one sudden head twitch
        ang = {"head": 5 * math.sin(t * 1.7) + 2 * math.sin(t * 4.1) + twitch,
               "torso": 1.2 * math.sin(t * 1.1),
               "arm_l": 4 * math.sin(t * 2.1 + 0.4) - 2.5 * math.sin(t * 0.7),
               "arm_r": -3.5 * math.sin(t * 2.6 + 1.3) + 12 * math.exp(-((t - 4.3) / 0.5) ** 2),
               "leg_l": 1.2 * math.sin(t * 1.3), "leg_r": -1.2 * math.sin(t * 1.3 + 0.8)}
        breathe = 1 + 0.018 * math.sin(t * 2.2)
        fig = rig.pose(ang, scales={"torso": (1 + 0.01 * math.sin(t * 2.2), breathe)})
        bg.alpha_composite(fig)
        draw_objects(bg, t, (bx, by))
        f = np.asarray(bg.convert("RGB")).astype(np.float32) / 255
        sm = ink_smoke(t)[..., None]
        f = f * (1 - 0.75 * sm) + 0.03 * sm
        f = f * (0.82 + 0.25 * flick * np.exp(-(((ROWS - by) / 700.0) ** 2)))[..., None] if i % 2 == 0 else f
        k = 0.0 if t < 0.55 else min(1.0, (t - 0.55) / 0.15) * (0.85 + 0.15 * math.sin(t * 9))
        f = np.clip(f + eye_layer(t, k, ang["head"], head_piv), 0, 1)
        src = Image.fromarray((f * 255).astype(np.uint8))
        z = 1.10 + 0.13 * (t / T1) + (0.05 * math.exp(-(t - 0.6) * 5) if t > 0.6 else 0)
        sh_ = (rng.normal(0, 6), rng.normal(0, 6)) if 0.6 < t < 0.9 or 3.55 < t < 3.7 else (0, 0)
        frame = place(src, W, H, z, 0.47, 0.34, jit[0] + sh_[0], jit[1] + sh_[1], jit[2])
        words, caps.y = cap1, 0.62
    else:
        tt = t - T1
        img = Image.fromarray((scene01 * 255).astype(np.uint8)).convert("RGBA")
        # a long shadow crosses the wall, dust floats, light flickers
        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0)); sd = ImageDraw.Draw(shadow)
        sx = -300 + tt / (T - T1) * (SW + 500)
        sd.ellipse([sx - 90, 120, sx + 90, 900], fill=(5, 6, 8, 150)); sd.ellipse([sx - 60, 40, sx + 60, 180], fill=(5, 6, 8, 150))
        img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(40)))
        draw_objects(img, t, (SW * 0.5, 80))
        # the conversations in his head: ink speech bubbles drift up and fade
        bub = Image.new("RGBA", img.size, (0, 0, 0, 0)); bd = ImageDraw.Draw(bub)
        for j in range(5):
            st = 0.25 + j * 0.55
            if tt < st:
                continue
            age = tt - st
            a = min(1.0, age / 0.4) * max(0.0, 1 - max(0.0, age - 2.2) / 0.8)
            if a <= 0:
                continue
            side = -1 if j % 2 else 1
            bx_ = SW * 0.5 + side * (60 + 35 * j) + 10 * math.sin(tt * 2 + j)
            by_ = 470 - age * 55
            w_, h_ = 120 + 15 * (j % 3), 70
            bd.ellipse([bx_ - w_ / 2, by_ - h_ / 2, bx_ + w_ / 2, by_ + h_ / 2], fill=(236, 230, 214, int(200 * a)), outline=(20, 20, 22, int(255 * a)), width=3)
            bd.polygon([(bx_ - side * 20, by_ + h_ / 2 - 6), (bx_ - side * 45, by_ + h_ / 2 + 28), (bx_ - side * 2, by_ + h_ / 2 - 2)], fill=(236, 230, 214, int(200 * a)), outline=(20, 20, 22, int(255 * a)))
            for q in range(3):
                yq = by_ - 16 + q * 15
                xs = [bx_ - w_ / 2 + 20 + k * 8 for k in range(int((w_ - 40) / 8))]
                pts = [(x, yq + 3 * math.sin(x * 0.4 + q + j)) for x in xs]
                bd.line(pts, fill=(25, 25, 28, int(230 * a)), width=2)
        img.alpha_composite(bub)
        f = np.asarray(img.convert("RGB")).astype(np.float32) / 255
        if i % 2 == 0:
            f = f * (0.92 + 0.1 * rng.random())
        src = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8))
        z = 1.14 - 0.07 * (tt / (T - T1))
        sh_ = (rng.normal(0, 7), rng.normal(0, 7)) if tt < 0.22 else (0, 0)
        frame = place(src, W, H, z, 0.5, 0.56 - 0.08 * (tt / (T - T1)), jit[0] + sh_[0], jit[1] + sh_[1], jit[2])
        words, caps.y = cap2, 0.12
    g = np.asarray(frame).astype(np.float32) / 255
    g = g * paper * vig * tmask
    if t > T - 0.6:
        g *= max(0.0, (T - t) / 0.6)
    img = Image.fromarray((np.clip(g, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    caps.draw(img, words, t, emph={"kim", "söhbətlər"})
    ff.stdin.write(img.convert("RGB").tobytes())
    if i % 60 == 0:
        print("frame", i, flush=True)
ff.stdin.close(); ff.wait(); wav.unlink()
print("ok", out)

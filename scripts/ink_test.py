#!/usr/bin/env python3
"""Short moving test of the ink-on-paper look: usage ink_test.py <char.png> <scene.png> <out.mp4>"""
import json, math, subprocess, sys
from pathlib import Path
import numpy as np
import soundfile as sf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ink import paper_overlay, torn_mask, eye_glow, place, Captions
import sound as S

W, H, FPS = 1080, 1920, 30
char = Image.open(sys.argv[1]).convert("RGB")
scene = Image.open(sys.argv[2]).convert("RGB")
out = Path(sys.argv[3])
EYES = [(322, 245, 17), (406, 246, 16)]   # in the 768x1344 source
T1, T = 5.2, 10.0
paper = paper_overlay(W, H, 3)
mask = torn_mask(W, H, 4)
caps = Captions(W, H)
cap1 = [("Bunu", 0.9), ("sənə", 1.25), ("heç", 1.6), ("kim", 1.85), ("deməyəcək.", 2.2)]
cap2 = [("Gecələr", 5.6), ("başında", 6.05), ("qurduğun", 6.55), ("söhbətlər...", 7.2)]
rng = np.random.default_rng(9)
char_np = np.asarray(char).astype(np.float32) / 255

# audio: drone + hits (ignite at 0.6 s, cut at T1)
n = int(T * S.SR)
bed = S.drone(n, 55.0) * S.db(-14)
fx = np.zeros(n)
S.place(fx, S.swell(0.6), 0.0, -12); S.place(fx, S.boom(3.0), 0.6, -2); S.place(fx, S.metal_hit(3.0, 160), 0.6, -12)
S.place(fx, S.boom(2.5, 70, 28), T1, -5); S.place(fx, S.heartbeat(), 8.2, -4)
mix = bed + fx * S.db(-4)
fade = np.ones(n); fade[-int(0.6 * S.SR):] = np.linspace(1, 0, int(0.6 * S.SR))
mix = (mix * fade); mix /= np.abs(mix).max() / 0.8
wav = out.with_suffix(".wav"); sf.write(str(wav), np.stack([mix, mix], 1).astype(np.float32), S.SR)

ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-r", str(FPS), "-i", "-", "-i", str(wav), "-vf", "noise=alls=10:allf=t+u,format=yuv420p",
                       "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-c:a", "aac", "-b:a", "192k",
                       "-af", "loudnorm=I=-14:TP=-1.5", "-shortest", "-movflags", "+faststart", str(out)],
                      stdin=subprocess.PIPE)
jit = (0, 0, 0)
for i in range(int(T * FPS)):
    t = i / FPS
    if i % 3 == 0:  # cutout boil: new tiny offset every 3 frames
        jit = (rng.normal(0, 1.6), rng.normal(0, 1.6), rng.normal(0, 0.18))
    if t < T1:
        k = 0.0 if t < 0.55 else min(1.0, (t - 0.55) / 0.18) * (0.85 + 0.15 * math.sin(t * 7))
        src = Image.fromarray((eye_glow(char_np, EYES, k) * 255).astype(np.uint8)) if k > 0 else char
        z = 1.12 + 0.14 * (t / T1) + (0.04 * math.exp(-(t - 0.6) * 5) if t > 0.6 else 0)
        shake = (rng.normal(0, 5), rng.normal(0, 5)) if 0.6 < t < 0.85 else (0, 0)
        frame = place(src, W, H, z, 0.47, 0.33 + 0.02 * (t / T1), jit[0] + shake[0], jit[1] + shake[1], jit[2])
        words = cap1
        caps.y = 0.60
    else:
        tt = t - T1
        z = 1.12 - 0.06 * (tt / (T - T1))
        shake = (rng.normal(0, 6), rng.normal(0, 6)) if tt < 0.2 else (0, 0)
        frame = place(scene, W, H, z, 0.5, 0.55 - 0.08 * (tt / (T - T1)), jit[0] + shake[0], jit[1] + shake[1], jit[2])
        words = cap2
        caps.y = 0.12
    f = np.asarray(frame).astype(np.float32) / 255
    g = f.mean(axis=2, keepdims=True)
    f = f * 0.25 + g * 0.75 if t >= T1 else f   # keep the scene near-monochrome; the eyes stay coloured
    flick = 0.96 + 0.05 * rng.random() if i % 2 == 0 else 1.0
    f = f * paper * flick
    f = f * mask                                  # torn frame, black outside
    if t > T - 0.5:
        f = f * max(0.0, (T - t) / 0.5)
    img = Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
    caps.draw(img, words, t, emph={"kim", "söhbətlər"})
    ff.stdin.write(img.convert("RGB").tobytes())
ff.stdin.close(); ff.wait(); wav.unlink()
print("ok", out)

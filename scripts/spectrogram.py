#!/usr/bin/env python3
"""Pictures of the recording, to check by eye what cannot be heard: retakes, a phone's vibration, where a word starts.
usage: spectrogram.py <raw.wav> <out.png> <a-b> [<a-b> ...]     (seconds; one row per stretch, a red tick every 0.1 s)
Reading it: s, ş, ç, z are dark clouds at the top; t, d, k, b, p are a white gap and a thin vertical line; vowels are
stacked bars at the bottom. Straight, perfectly level lines that hold for 0.3 s are not speech: a phone buzzing."""
import sys
import numpy as np, soundfile as sf
from PIL import Image, ImageDraw
from scipy.signal import resample_poly
x, sr = sf.read(sys.argv[1], always_2d=True); x = resample_poly(x.mean(1), 16000, sr); R = 16000; PX = 420; N = 256
def row(a, b):
    f = [20 * np.log10(np.abs(np.fft.rfft(np.r_[np.diff(x[int(a * R + i * R / PX):][:N + 1]), np.zeros(N)][:N] * np.hanning(N), 1024))[:384] + 1e-5) for i in range(int((b - a) * PX))]
    S = np.array(f).T[::-1]; im = Image.fromarray((255 * (1 - np.clip((S - S.max() + 65) / 65, 0, 1))).astype(np.uint8)).convert("RGB"); d = ImageDraw.Draw(im)
    for k in range(int(np.ceil(a * 10)), int(b * 10) + 1):
        X = (k / 10 - a) * PX; d.line([(X, 0), (X, 20 if k % 5 == 0 else 8)], fill=(255, 0, 0))
        if k % 2 == 0: d.text((X + 2, 8), f"{k / 10:.1f}", fill=(200, 0, 0))
    return im
ims = [row(*map(float, s.split("-"))) for s in sys.argv[3:]]
out = Image.new("RGB", (max(i.width for i in ims), 390 * len(ims)), "white")
for k, i in enumerate(ims): out.paste(i, (0, 390 * k))
out.save(sys.argv[2])

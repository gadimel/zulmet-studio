#!/usr/bin/env python3
"""Darker sound design pieces for the ink look: dissonant drone, creaks, reversed whispers,
breaths, risers, scrapes. All synthesised here (whispers come from espeak-ng's whisper voice,
reversed), so nothing needs a licence."""
import subprocess, tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
rng = np.random.default_rng(13)


def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo, hi], "band", fs=SR, output="sos"), x)
def lp(x, f, o=2): return sosfilt(butter(o, f, "low", fs=SR, output="sos"), x)
def hp(x, f, o=2): return sosfilt(butter(o, f, "high", fs=SR, output="sos"), x)
def db(x): return 10 ** (x / 20)


def norm(x, p=1.0):
    m = np.abs(x).max()
    return x / m * p if m > 0 else x


def drone(n):
    t = np.arange(n) / SR
    bend = 1 - 0.03 * (t / t[-1])                  # everything slowly sinks
    out = np.zeros(n)
    for f, g in [(41.2, 1.0), (43.65, 0.8), (55.0, 0.6), (58.27, 0.45), (82.4, 0.25)]:
        ph = 2 * np.pi * np.cumsum(f * bend) / SR + rng.random() * 6
        out += g * np.sin(ph) + 0.3 * g * np.sin(2 * ph + 1)
    out = lp(out, 260, 4)
    glass = (np.sin(2 * np.pi * 880 * t) + np.sin(2 * np.pi * 932.3 * t)) * 0.04 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 6.5))
    rumble = lp(rng.standard_normal(n), 90, 4) * 2.5
    air = bp(rng.standard_normal(n), 300, 1400) * 0.12 * (0.5 + 0.5 * np.sin(2 * np.pi * t / 8 + 2))
    return norm(out + glass + rumble + air)


def creak(dur=1.4, f0=110):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f0 * (1 + 0.25 * np.sin(2 * np.pi * t / dur * 1.3)) * (1 + 0.06 * rng.standard_normal(n).cumsum() / np.sqrt(np.arange(1, n + 1)))
    ph = np.cumsum(f) / SR
    pulses = (ph % 1.0 < 0.06).astype(float) * (0.6 + 0.4 * rng.random(n))
    x = bp(pulses, 250, 1800) + 0.3 * bp(pulses, 1800, 4000)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.7
    return norm(x * env)


def espeak_whisper(words, wd):
    wav = Path(wd) / "wh.wav"
    subprocess.run(["espeak-ng", "-v", "az+whisper", "-s", "105", "-p", "20", "-w", str(wav), words], check=True)
    out = Path(wd) / "wh2.wav"
    subprocess.run(["sox", str(wav), "-r", str(SR), str(out), "reverse", "pitch", "-350", "reverb", "70", "50", "100", "100", "30", "reverse"], check=True)
    x, _ = sf.read(str(out), dtype="float32")
    return norm(x[:, 0] if x.ndim > 1 else x)


def whispers(dur):
    wd = tempfile.mkdtemp()
    x = espeak_whisper("sirr qaranlıq sən məni eşidirsən burax qal qaranlıq sirr", wd)
    x = x[::-1].copy()                               # reversed: unintelligible
    n = int(dur * SR)
    out = np.zeros(n)
    i = 0
    while i < n:
        seg = x[: min(len(x), n - i)]
        out[i:i + len(seg)] += seg
        i += len(seg) + int(rng.uniform(0.3, 1.2) * SR)
    t = np.arange(n) / SR
    return norm(hp(out, 500) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 3.3)))


def breath(dur=2.6):
    n = int(dur * SR); t = np.arange(n) / SR
    env = np.where(t < dur * 0.45, np.sin(np.pi * t / (dur * 0.9)), np.sin(np.pi * (t - dur * 0.45) / (dur * 1.1) + np.pi / 2))
    env = np.clip(env, 0, 1) ** 1.5
    x = bp(rng.standard_normal(n), 250, 1600) * env + lp(rng.standard_normal(n), 150) * env * 0.5
    return norm(x)


def sub_hit(dur=3.5, f0=70, f1=24):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.25)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 1.1)
    x += hp(rng.standard_normal(n), 1500) * np.exp(-t / 0.02) * 0.3
    return norm(x)


def riser(dur=1.2):
    n = int(dur * SR); t = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 600, 7000) * (t / dur) ** 3
    x += np.sin(2 * np.pi * np.cumsum(120 + 900 * (t / dur) ** 2) / SR) * (t / dur) ** 4 * 0.4
    return norm(x)


def scrape(dur=1.8):
    n = int(dur * SR); t = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 2500, 6000) * (0.5 + 0.5 * np.sin(2 * np.pi * 37 * t))
    for k, r in enumerate([1.0, 2.37, 3.91]):
        x += np.sin(2 * np.pi * 410 * r * t) * 0.15 / (k + 1)
    return norm(x * np.sin(np.pi * t / dur))


def heartbeat(n_beats=4, bpm=62):
    gap = 60 / bpm
    n = int((n_beats * gap + 0.6) * SR); out = np.zeros(n)
    for b in range(n_beats):
        for off, g in [(0, 1.0), (0.24, 0.65)]:
            h = sub_hit(0.5, 65, 38)
            i = int((b * gap + off) * SR); m = min(len(h), n - i); out[i:i + m] += h[:m] * g
    return norm(lp(out, 150))


def put(buf, x, t, gain):
    i = int(max(0, t) * SR); m = min(len(x), len(buf) - i)
    if m > 0:
        buf[i:i + m] += x[:m] * db(gain)


def cane_strike(dur=2.5):
    """A heavy cane struck once on a wooden floor in a closed room: dull knock, deep body, short room."""
    n = int(dur * SR); t = np.arange(n) / SR
    x = np.zeros(n)
    for f, tau, g in [(92, 0.28, 1.0), (158, 0.18, 0.7), (243, 0.12, 0.5), (412, 0.07, 0.35), (735, 0.035, 0.25), (1210, 0.02, 0.15)]:
        x += g * np.sin(2 * np.pi * f * (1 - 0.04 * (1 - np.exp(-t / 0.05))) * t + rng.random()) * np.exp(-t / tau)
    x += 1.2 * np.sin(2 * np.pi * 44 * t) * np.exp(-t / 0.42)                  # weight of the floor
    click = hp(rng.standard_normal(n), 1800) * np.exp(-t / 0.004) * 0.6        # wood contact
    x = x + click
    x = np.tanh(1.6 * x / np.abs(x).max())
    # closed room: a few early reflections + short dark tail
    y = x.copy()
    for d, g in [(0.011, 0.45), (0.017, 0.35), (0.023, 0.3), (0.031, 0.22), (0.047, 0.15)]:
        k = int(d * SR); y[k:] += g * x[:-k]
    tail = lp(rng.standard_normal(n), 900) * np.exp(-t / 0.35) * 0.05
    y = lp(y, 3500) + np.convolve(np.abs(x[:2000]).sum() * 0 + tail, [1], "same")
    return norm(y)

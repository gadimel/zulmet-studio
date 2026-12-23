#!/usr/bin/env python3
"""Sound design for a Zülmət episode: dark drone bed, wind, sub rumble, stings on story beats,
voice ducking, master to about -14 LUFS. Everything is synthesised here (no licensed samples).

usage: sound.py <workdir>   (reads voice.wav + timing.json, writes mix.wav and env.json)
"""
import json, subprocess, sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
SR = 48000
rng = np.random.default_rng(7)


def lp(x, f, order=2):
    return sosfilt(butter(order, f, "low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, "high", fs=SR, output="sos"), x)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], "band", fs=SR, output="sos"), x)


def saw(f, t, phase=0.0):
    ph = (f * t + phase) % 1.0
    return 2 * ph - 1


def db(x):
    return 10 ** (x / 20)


def drone(n, key):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f, g in [(key, 1.0), (key * 1.002, 0.8), (key * 1.4983, 0.45), (key * 0.5, 0.7), (key * 2.0 * 1.003, 0.25)]:
        out += g * saw(f, t, rng.random())
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * t / 11.0)
    # time-varying lowpass approximated by crossfading two filtered copies
    a, b = lp(out, 180, 4), lp(out, 520, 4)
    out = a * (1 - lfo) + b * lfo
    # high eerie cluster (minor second rub), slow tremolo
    hi = (np.sin(2 * np.pi * key * 16 * t) + np.sin(2 * np.pi * key * 16 * 1.059 * t)) * 0.06
    hi *= 0.5 + 0.5 * np.sin(2 * np.pi * t / 7.3 + 1.0)
    out += hi
    # wind
    wind = bp(rng.standard_normal(n), 250, 1100) * (0.35 + 0.3 * np.sin(2 * np.pi * t / 9.0 + 2))
    out += wind * 0.5
    # sub rumble
    out += 0.6 * np.sin(2 * np.pi * 31 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * t / 5.5))
    return out / np.abs(out).max()


def env_exp(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def boom(dur=3.0, f0=90, f1=28):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.18)
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * env_exp(n, 0.9)
    click = hp(rng.standard_normal(n), 800) * env_exp(n, 0.012) * 0.4
    return body + click


def metal_hit(dur=4.0, base=180):
    n = int(dur * SR); t = np.arange(n) / SR
    out = np.zeros(n)
    for k, r in enumerate([1.0, 2.76, 5.40, 8.93, 13.34, 1.51]):
        out += np.sin(2 * np.pi * base * r * t + rng.random() * 6) * env_exp(n, 1.6 / (1 + k * 0.6)) / (1 + k)
    return out * 0.6


def swell(dur=1.6):
    n = int(dur * SR); t = np.arange(n) / SR
    x = bp(rng.standard_normal(n), 400, 6000) * (t / dur) ** 3
    x += np.sin(2 * np.pi * (200 + 800 * (t / dur) ** 2) * t) * (t / dur) ** 4 * 0.3
    return x / np.abs(x).max()


def heartbeat(dur=1.4):
    n = int(dur * SR); out = np.zeros(n)
    for st, g in [(0.0, 1.0), (0.28, 0.7)]:
        b = boom(0.6, 70, 38)
        i = int(st * SR); m = min(len(b), n - i); out[i:i + m] += b[:m] * g
    return lp(out, 160)


def place(buf, x, t, gain_db):
    i = int(max(0, t) * SR)
    m = min(len(x), len(buf) - i)
    if m > 0:
        buf[i:i + m] += x[:m] * db(gain_db)


def reverb(x, wd, name, amt=70):
    a = wd / f"{name}_in.wav"; b = wd / f"{name}_out.wav"
    pk = max(1e-6, np.abs(x).max())
    sf.write(str(a), (x / pk * 0.3).astype(np.float32), SR)
    subprocess.run(["sox", str(a), str(b), "reverb", str(amt), "50", "100", "100", "20", "0"], check=True)
    y, _ = sf.read(str(b), dtype="float32")
    if y.ndim > 1:
        y = y[:, 0]
    return np.pad(y, (0, max(0, len(x) - len(y))))[: len(x)] * pk / 0.3


def main():
    wd = Path(sys.argv[1])
    style = json.loads((ROOT / "style" / "style.json").read_text())
    mcfg = style["music"]
    timing = json.loads((wd / "timing.json").read_text())
    voice, _ = sf.read(str(wd / "voice.wav"), dtype="float32", always_2d=True)
    n = len(voice)
    T = n / SR

    bed = drone(n, mcfg["key_hz"])
    fade_in = np.clip(np.arange(n) / (SR * 1.2), 0, 1)
    end_cut = int((T - 1.6) * SR)
    fade_out = np.ones(n); fade_out[end_cut:] = np.linspace(1, 0, n - end_cut) ** 2
    bed *= fade_in * fade_out

    fx = np.zeros(n)
    cues = []
    lines = timing["lines"]
    # opening: swell into boom + metal hit right as the first word lands
    first = lines[0]["t0"]
    place(fx, swell(1.3), first - 1.3, -10)
    place(fx, boom(3.5), first - 0.05, 0)
    place(fx, metal_hit(4.0, 150), first - 0.05, -9)
    cues.append({"t": first - 0.05, "k": "hook"})
    for ln in lines[1:]:
        k = ln.get("fx")
        if k == "name":
            place(fx, boom(3.0, 70, 26), ln["t0"] - 0.05, -4)
            cues.append({"t": ln["t0"] - 0.05, "k": "name"})
        elif k == "reveal":
            place(fx, heartbeat(), ln["t1"] + 0.15, -2)
            cues.append({"t": ln["t1"] + 0.15, "k": "reveal"})
        elif k == "accent":
            place(fx, boom(2.5, 60, 30), ln["t1"] + 0.1, -7)
            place(fx, metal_hit(3.0, 220), ln["t1"] + 0.1, -16)
            cues.append({"t": ln["t1"] + 0.1, "k": "accent"})
        elif k == "outro":
            place(fx, swell(1.8), ln["t1"] - 0.2, -9)
            place(fx, boom(4.0, 80, 24), ln["t1"] + 1.6, -1)
            cues.append({"t": ln["t1"] + 1.6, "k": "end"})
    fx = reverb(fx, wd, "fx", 75)

    # duck the bed under the voice
    v = np.abs(voice[:, 0])
    k = int(0.08 * SR)
    venv = np.convolve(v, np.ones(k) / k, mode="same")
    venv = venv / max(1e-6, venv.max())
    duck = 1 - 0.45 * np.clip(venv * 4, 0, 1)
    duck = lp(duck, 6)
    music = bed * db(mcfg["drone_gain_db"]) * duck + fx * db(mcfg["sting_gain_db"])

    mix = voice.copy()
    mix[:, 0] += music; mix[:, 1] += music * 0.97
    mix /= max(1e-6, np.abs(mix).max()) / 0.95
    raw = wd / "mix_raw.wav"
    sf.write(str(raw), mix, SR, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", str(SR), str(wd / "mix.wav")], check=True)

    # per-frame envelopes for the picture: voice (mouth, eyes), hits (shake, flash)
    fps = style["format"]["fps"]
    nf = int(T * fps)
    hop = SR // fps
    def frame_env(x):
        e = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(nf)])
        return (e / max(1e-6, e.max())).round(4).tolist()
    (wd / "env.json").write_text(json.dumps({"fps": fps, "frames": nf, "cues": cues, "voice": frame_env(voice[:, 0]),
                                             "hits": frame_env(lp(fx, 200))}))
    print(f"mix ok {T:.1f}s, {nf} frames")


if __name__ == "__main__":
    main()

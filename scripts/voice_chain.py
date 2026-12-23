#!/usr/bin/env python3
"""Zülmət's voice "D": Elcan's edited recording -> the entity's voice.

usage: voice_chain.py <edited.wav> <out.wav> [--rasp 0.28] [--grit 0.10] [--drive 3] [--second 0.55] [--lowfix dB]

Chain (chosen by Elcan for Sirr 1, Dec 2026):
  rasp in the voice itself: irregular 25-70 Hz flutter on the voice (amount --rasp) and a thin gritty
  1.2-4.5 kHz layer that only sounds while he speaks (--grit), never a hiss bed under the words;
  --lowfix   : low shelf at 180 Hz on the recording first, to even out a boomy close-mic take;
  main voice  : pitch -320 cents, low cut 70 Hz, +3 dB at 150 Hz, presence +6 dB at 3 kHz (keeps words clear);
  second voice: pitch -390 cents, low-passed at 3.5 kHz, 22 ms behind, at --second of the main level;
  sub layer   : one octave down, low-passed at 380 Hz, quiet (adds weight, not mud);
  then compression, light overdrive (--drive) and a short dark room reverb, normalised to -1.5 dB peak.
"""
import subprocess, sys, tempfile
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt

a = sys.argv[1:]; opt = {"--lowfix": 0.0, "--rasp": 0.28, "--grit": 0.10, "--drive": 3.0, "--second": 0.55}
pos = []; i = 0
while i < len(a):
    if a[i] in opt: opt[a[i]] = float(a[i + 1]); i += 2
    else: pos.append(a[i]); i += 1
src, out = pos
x, sr = sf.read(src, dtype="float64", always_2d=True); x = x.mean(1)
rng = np.random.default_rng(7)
bp = lambda y, lo, hi: sosfilt(butter(2, [lo, hi], "band", fs=sr, output="sos"), y)
lp = lambda y, f: sosfilt(butter(2, f, "low", fs=sr, output="sos"), y)
env = lp(np.abs(x), 12); env /= env.max() + 1e-9
fl = bp(rng.standard_normal(len(x)), 25, 70); fl /= np.abs(fl).max() + 1e-9
y = x * (1 + opt["--rasp"] * fl)
g = bp(x, 900, 5000); g = np.tanh(6 * g / (np.abs(g).max() + 1e-9)); g = bp(g, 1200, 4500) * env * np.clip(env * 3, 0, 1)
y = y + opt["--grit"] * g / (np.abs(g).max() + 1e-9) * np.abs(x).max()
y = y / (np.abs(y).max() + 1e-9) * 0.9

def sox(*args):
    r = subprocess.run(["sox", *map(str, args)], capture_output=True, text=True)
    if r.returncode: raise SystemExit(r.stderr)
with tempfile.TemporaryDirectory() as td:
    sf.write(f"{td}/r0.wav", y, sr, subtype="FLOAT")
    sox(f"{td}/r0.wav", f"{td}/r.wav", "bass", opt["--lowfix"], 180)   # a boomy (close-mic) take: --lowfix -6
    sox(f"{td}/r.wav", f"{td}/a.wav", "gain", -8, "highpass", 70, "pitch", -320, "bass", 3, 150,
        "equalizer", 3000, "1.0q", 6, "lowpass", 9000)
    sox(f"{td}/r.wav", f"{td}/b.wav", "gain", -8, "highpass", 70, "pitch", -390, "lowpass", 3500, "delay", 0.022)
    sox(f"{td}/r.wav", f"{td}/c.wav", "gain", -8, "pitch", -1200, "lowpass", 380)
    sox("-m", "-v", 1.0, f"{td}/a.wav", "-v", opt["--second"], f"{td}/b.wav", "-v", 0.3, f"{td}/c.wav", f"{td}/m.wav")
    sox(f"{td}/m.wav", out, "gain", "-n", -8, "compand", "0.01,0.20", "-60,-60,-40,-22,-20,-11,0,-6", -2,
        "overdrive", opt["--drive"], 4, "reverb", 22, 60, 40, 100, 6, -6, "gain", "-n", -1.5)
print("written", out)

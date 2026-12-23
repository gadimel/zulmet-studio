#!/usr/bin/env python3
"""Zülmət's voice "D": Elcan's edited recording -> the entity's voice.

usage: voice_chain.py <edited.wav> <out.wav> [--rasp 0.28] [--grit 0.10] [--drive 3] [--second 0.55] [--lowfix auto|dB] [--spread 8|off]

Chain (chosen by Elcan for Sirr 1, Dec 2026):
  rasp in the voice itself: irregular 25-70 Hz flutter on the voice (amount --rasp) and a thin gritty
  1.2-4.5 kHz layer that only sounds while he speaks (--grit), never a hiss bed under the words;
  --lowfix   : low shelf at 180 Hz on the recording first, to even out a boomy close-mic take.
               auto (default) measures it: L = level of 60-150 Hz minus 400-1000 Hz in the louder half of the
               speech; Elcan's Dec 22 take had L = 2.7 dB and needed nothing, the Dec 23 take had L = 8.8 dB and
               needed -11. Rule: lowfix = -1.8 * (L - 2.7), kept between -14 and 0;
  main voice  : pitch -320 cents, low cut 70 Hz, +3 dB at 150 Hz, presence +6 dB at 3 kHz (keeps words clear);
  second voice: pitch -390 cents, low-passed at 3.5 kHz, 22 ms behind, at --second of the main level;
  sub layer   : one octave down, low-passed at 380 Hz, quiet (adds weight, not mud);
  then compression, light overdrive (--drive) and a short dark room reverb, normalised to -1.5 dB peak;
  spread (--spread, dB under the voice, default 8; Elcan chose it Dec 23 2026, "Belə qalsın"): the voice itself
  spreads into a wide dark space that rises and falls with the words. It is a convolution with smooth noise, a
  different one left and right (lows fade over 1.9 s, highs over 0.8 s, 40 ms soft build-up, 18 ms pre-delay), so
  there are no separate echoes and nothing rings at a fixed pitch. Tuned strings (sympathetic resonance) were tried
  and rejected: never add them. The output is stereo and has 2.3 s more at the end for the tail.
"""
import subprocess, sys, tempfile
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt

a = sys.argv[1:]; opt = {"--spread": "8", "--lowfix": "auto", "--rasp": 0.28, "--grit": 0.10, "--drive": 3.0, "--second": 0.55}
pos = []; i = 0
while i < len(a):
    if a[i] in opt: opt[a[i]] = a[i + 1] if a[i + 1] in ("auto", "off") else float(a[i + 1]); i += 2
    else: pos.append(a[i]); i += 1
src, out = pos
x, sr = sf.read(src, dtype="float64", always_2d=True); x = x.mean(1)
if opt["--lowfix"] == "auto":
    N = 4096; f = np.fft.rfftfreq(N, 1 / sr); fr = [x[i:i + N] for i in range(0, len(x) - N, N)]
    lv = np.array([np.sqrt((q ** 2).mean()) for q in fr]); keep = lv > np.percentile(lv, 50)
    S = np.mean([np.abs(np.fft.rfft(q * np.hanning(N))) ** 2 for q, k_ in zip(fr, keep) if k_], 0)
    band = lambda lo, hi: 10 * np.log10(S[(f >= lo) & (f < hi)].mean())
    L = band(60, 150) - band(400, 1000)
    opt["--lowfix"] = round(float(np.clip(-1.8 * (L - 2.7), -14, 0)), 1)
    print(f"low-end excess {L:.1f} dB -> --lowfix {opt['--lowfix']}")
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
if opt["--spread"] != "off":
    from scipy.signal import fftconvolve
    v, sr2 = sf.read(out, dtype="float64", always_2d=True); v = v.mean(1)
    v = np.r_[v, np.zeros(int(2.3 * sr2))]
    rs = np.random.default_rng(11); n = int(2.2 * sr2); t = np.arange(n) / sr2
    def ir():
        lo = sosfilt(butter(2, 1200, "low", fs=sr2, output="sos"), rs.standard_normal(n)) * np.exp(-6.9 * t / 1.9)
        hi = sosfilt(butter(2, 1200, "high", fs=sr2, output="sos"), rs.standard_normal(n)) * np.exp(-6.9 * t / 0.8)
        h = (lo + 0.6 * hi) * np.clip(t / 0.04, 0, 1)
        h = np.r_[np.zeros(int(0.018 * sr2)), h]
        return h / np.sqrt((h ** 2).sum())
    hl, hr = ir(), ir()
    src_ = sosfilt(butter(2, [150, 7000], "band", fs=sr2, output="sos"), v)
    wet = np.stack([fftconvolve(src_, hl)[:len(v)], fftconvolve(src_, hr)[:len(v)]], 1)
    body = slice(0, len(v) - int(2.3 * sr2))             # level of the whole voice track, pauses included (as approved)
    dry_rms = np.sqrt((v[body] ** 2).mean()); wet_rms = np.sqrt((wet[body] ** 2).mean())
    wet *= dry_rms / wet_rms * 10 ** (-float(opt["--spread"]) / 20)
    st = np.stack([v, v], 1) + wet
    sf.write(out, st / np.abs(st).max() * 0.89, sr2, subtype="FLOAT")
print("written", out)

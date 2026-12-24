#!/usr/bin/env python3
"""Cut a voice recording into clean lines and lay them out on the video's time line.

usage: edit_voice.py <raw.wav> <lines.json> <out.wav> <timing.json> [--speed 1.15] [--denoise 0.08] [--gap 0.9] [--max-pause 0.42] [--first 1.42]

lines.json: [{"line": 1, "src": [a, b]}, ...]  rough start/end (s) of each line's good take in the raw file,
            in line order. Anything outside these ranges (first wrong takes, asides, breaths) is dropped.
            Optional "gap_before": s, to give one line a longer (or shorter) pause before it.
            Optional "marks": {"word": s, ...}: the raw time where a caption word starts, read off a spectrogram
            (scripts/spectrogram.py), for words the automatic match gets wrong; align_words.py uses them as they are.

What it does:
  1. light denoise (sox noiseprof on the quietest 1.5 s, noisered <amount>), peak-safe gain;
  2. inside each line range finds the speech pieces (full band 90-8000 Hz over the noise floor), keeps
     every quiet word ending (a piece ends only when the level is back within 4 dB of the floor, plus a tail);
  3. lays the pieces out: line 1 at --first, pauses inside a line kept but capped at --max-pause,
     --gap between the end of one line and the start of the next;
  4. speeds the speech up to --speed (1.15x is Zülmət's default, Elcan Dec 23) with sox tempo -s: pitch and tone
     stay, pauses shrink with it, line 1 stays at --first;
  5. writes the edited wav (48 kHz mono) and timing.json [{line, src:[a,b], dst:[a,b]}] (speech, not tails).
"""
import json, subprocess, sys, tempfile, os
import numpy as np, soundfile as sf
from scipy.signal import butter, sosfilt

args = sys.argv[1:]
opt = {"--speed": 1.15, "--denoise": 0.08, "--gap": 0.9, "--max-pause": 0.42, "--first": 1.42}
pos = []
i = 0
while i < len(args):
    if args[i] in opt:
        opt[args[i]] = float(args[i + 1]); i += 2
    else:
        pos.append(args[i]); i += 1
raw, lines_p, out_p, tm_p = pos
lines = json.load(open(lines_p))
SR = 48000; H = 0.01; PRE = 0.10; TAIL = 0.28; FADE = 0.18

x, sr = sf.read(raw, dtype="float64", always_2d=True); x = x.mean(1)
if sr != SR:
    raise SystemExit("resample to 48 kHz first (ffmpeg -ar 48000)")
# 1. denoise on the quietest 1.5 s
hop = int(H * SR); rms = np.sqrt(np.convolve(x ** 2, np.ones(hop) / hop, "same")[::hop])
w = int(1.5 / H); k = np.argmin(np.convolve(rms, np.ones(w), "valid"))
with tempfile.TemporaryDirectory() as td:
    sf.write(f"{td}/in.wav", x, SR, subtype="FLOAT"); sf.write(f"{td}/n.wav", x[k * hop:(k + w) * hop], SR, subtype="FLOAT")
    if opt["--denoise"] > 0:
        subprocess.run(["sox", f"{td}/n.wav", "-n", "noiseprof", f"{td}/n.prof"], check=True)
        subprocess.run(["sox", f"{td}/in.wav", f"{td}/c.wav", "noisered", f"{td}/n.prof", str(opt["--denoise"])], check=True)
        x, _ = sf.read(f"{td}/c.wav", dtype="float64")
x = x / (np.abs(x).max() + 1e-9) * 0.89

# 2. speech pieces
y = sosfilt(butter(4, [90, 8000], "band", fs=SR, output="sos"), x)
env = 20 * np.log10(np.sqrt(np.convolve(y ** 2, np.ones(hop) / hop, "same")[::hop]) + 1e-9)
floor = np.percentile(env, 8)
def voiced(a, b):
    """share of 30 ms frames with a clear pitch (autocorrelation over 0.5 at 60-300 Hz) is over 20 %"""
    N = int(0.03 * SR); hits = n = 0
    for t in np.arange(a, b - 0.03, 0.01):
        fr = x[int(t * SR):int(t * SR) + N]; fr = fr - fr.mean(); ac = np.correlate(fr, fr, "full")[N - 1:]
        if ac[0] <= 0: continue
        n += 1; hits += ac[int(SR / 300):int(SR / 60)].max() / ac[0] > 0.5
    return n and hits / n > 0.2

def pieces(a, b):
    i0, i1 = int(a / H), int(b / H); e = env[i0:i1]
    on = e > floor + 16
    idx = np.where(on)[0]
    if not len(idx):
        return []
    runs = []; s = p = idx[0]
    for j in idx[1:]:
        if j - p > 18:          # a pause of 0.18 s or more splits a piece
            runs.append([s, p]); s = j
        p = j
    runs.append([s, p])
    out = []
    for s, p in runs:
        if p - s < 6:            # under 60 ms: click or breath
            continue
        if p - s < 40 and not voiced((i0 + s) * H, (i0 + p + 1) * H):
            continue             # a short piece with no voice in it: a breath, not a word
        s_lim = max(0, s - 15); p_lim = min(len(e) - 1, p + 35)
        while s > s_lim and e[s - 1] > floor + 11: s -= 1     # soft onsets (s, f, h), at most 0.15 s, no breath before
        while p < p_lim and e[p + 1] > floor + 7: p += 1     # quiet word endings, at most 0.35 s
        out.append([round((i0 + s) * H, 2), round((i0 + p + 1) * H, 2)])
    merged = []
    for pc in out:
        if merged and pc[0] - merged[-1][1] < 0.12:
            merged[-1][1] = pc[1]
        else:
            merged.append(pc)
    return merged

# 3. layout
total = int(SR * (sum(l["src"][1] - l["src"][0] for l in lines) + 10 + opt["--first"] + opt["--gap"] * len(lines)))
buf = np.zeros(total); timing = []; t = opt["--first"]
def place(a, b, at):
    s0, s1 = int((a - PRE) * SR), int((b + TAIL) * SR)
    seg = x[max(0, s0):s1].copy(); n_in = int(0.012 * SR); n_out = int(FADE * SR)
    seg[:n_in] *= np.linspace(0, 1, n_in); seg[-n_out:] *= np.cos(np.linspace(0, np.pi / 2, n_out)) ** 2
    d0 = int((at - PRE) * SR); buf[d0:d0 + len(seg)] += seg
for n, l in enumerate(lines):
    ps = pieces(*l["src"])
    if not ps:
        raise SystemExit(f"line {l['line']}: no speech found in {l['src']}")
    if n:
        t += l.get("gap_before", opt["--gap"])
    for j, (a, b) in enumerate(ps):
        if j:
            t += min(a - ps[j - 1][1], opt["--max-pause"])
        place(a, b, t)
        timing.append({"line": l["line"], "src": [a, b], "dst": [round(t, 3), round(t + b - a, 3)]})
        if j == 0 and l.get("marks"): timing[-1]["marks"] = l["marks"]
        t += b - a
end = int((t + TAIL + 0.5) * SR); buf = buf[:end]
F = opt["--speed"]; T0 = opt["--first"]
if abs(F - 1) > 1e-3:
    with tempfile.TemporaryDirectory() as td:
        s0 = int((T0 - PRE) * SR); sf.write(f"{td}/t.wav", buf[s0:], SR, subtype="FLOAT")
        subprocess.run(["sox", f"{td}/t.wav", f"{td}/s.wav", "tempo", "-s", str(F)], check=True)
        y, _ = sf.read(f"{td}/s.wav", dtype="float64")
    buf = np.r_[np.zeros(int((T0 - PRE / F) * SR)), y]
    for tm in timing:
        tm["dst"] = [round(T0 + (v - T0) / F, 3) for v in tm["dst"]]
    t = T0 + (t - T0) / F
sf.write(out_p, buf, SR, subtype="FLOAT")
json.dump(timing, open(tm_p, "w"), indent=1)
print(f"floor {floor:.1f} dB, {len(timing)} pieces, voice ends {t:.2f} s")
for tm in timing:
    print(tm)

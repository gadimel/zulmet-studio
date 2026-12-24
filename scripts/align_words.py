#!/usr/bin/env python3
"""Word-by-word caption times from the voice itself, with no downloaded speech model.

usage: align_words.py <episode.json> <edited.wav> <timing.json> <words_out.json>

The text of every line is known (the episode's captions). For each line:
  1. every word is spoken by espeak-ng (Azerbaijani voice "az"), so its length and sound are known;
     numbers are spoken as words (episode "say": {"2010-cu": "iki min onuncu", ...}), the caption keeps the digits;
  2. the words are shared out over the line's speech pieces (pauses fall between words) so each piece's
     length fits the words in it;
  3. inside each piece the espeak words are matched to Elcan's speech with MFCC + dynamic time warping;
  4. each word start is moved to the nearest real sound onset within 80 ms, and kept inside its piece.
words_out.json: [{"line": n, "words": [[word, start, end, sure], ...]}]  (times in video seconds,
"sure" 0..1 is low where the match and the onsets disagree). Lines are numbered as in timing.json
(1 = the entity's opening line, 2.. = the scenes in order; scenes split into two shots share a line).
"""
import json, subprocess, sys, tempfile, copy
import numpy as np, soundfile as sf
from scipy.fft import dct
from scipy.signal import resample_poly, butter, sosfilt

ep_p, wav_p, tm_p, out_p = sys.argv[1:5]
e = json.load(open(ep_p)); tm = json.load(open(tm_p)); say = e.get("say", {})
x, sr = sf.read(wav_p, dtype="float64", always_2d=True); x = x.mean(1)

base = []
for s in e["scenes"]:
    if base and s["image"] == base[-1]["image"] and s.get("second_shot"):
        base[-1]["caption"] = base[-1]["caption"] + s["caption"]
    else:
        base.append(copy.deepcopy(s))
texts = [[w for w, _ in e["character"]["caption"]]] + [[w for w, _ in s["caption"]] for s in base]

HOP = 0.01
def mfcc(y, rate):
    N = int(0.025 * rate); H = int(HOP * rate); w = np.hamming(N); nf = 1024 if rate <= 24000 else 2048
    f = np.fft.rfftfreq(nf, 1 / rate); mel = lambda h: 2595 * np.log10(1 + h / 700)
    m = np.linspace(mel(100), mel(7000), 28); hz = 700 * (10 ** (m / 2595) - 1)
    fb = np.array([np.clip(np.minimum((f - hz[i]) / (hz[i + 1] - hz[i]), (hz[i + 2] - f) / (hz[i + 2] - hz[i + 1])), 0, None) for i in range(26)])
    y = np.r_[y, np.zeros(N)]
    F = np.array([np.abs(np.fft.rfft(y[i:i + N] * w, nf)) ** 2 for i in range(0, len(y) - N, H)])
    C = dct(np.log(F @ fb.T + 1e-10), norm="ortho")[:, 1:13]
    d = np.gradient(C, axis=0)
    C = np.hstack([C, d])
    return (C - C.mean(0)) / (C.std(0) + 1e-6)

def espeak(word):
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["espeak-ng", "-v", "az", "-s", "150", "-w", f.name, word], check=True, capture_output=True)
        y, r = sf.read(f.name, dtype="float64")
    y = resample_poly(y, sr, r)
    env = np.sqrt(np.convolve(y ** 2, np.ones(240) / 240, "same")); on = np.where(env > env.max() * 0.03)[0]
    return y[on[0]:on[-1] + 1] if len(on) else y

def onsets(y):
    """frames where the sound starts: rises of band energy (spectral flux), 10 ms frames"""
    H = int(HOP * sr); N = int(0.02 * sr)
    F = np.array([np.abs(np.fft.rfft(y[i:i + N] * np.hanning(N))) for i in range(0, max(1, len(y) - N), H)])
    L = np.log(F + 1e-6); flux = np.r_[0, np.clip(np.diff(L, axis=0), 0, None).sum(1)]
    flux = np.convolve(flux, np.ones(3) / 3, "same"); thr = np.median(flux) + 0.5 * flux.std()
    return [i for i in range(1, len(flux) - 1) if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]

def dtw_path(A, B):
    n, m = len(A), len(B)
    D = np.sqrt(((A[:, None] - B[None]) ** 2).sum(2))
    band = max(abs(n - m), int(0.35 * max(n, m))) + 10
    R = np.full((n + 1, m + 1), np.inf); R[0, 0] = 0
    for i in range(1, n + 1):
        jc = i * m / n; j0 = max(1, int(jc - band)); j1 = min(m, int(jc + band))
        for j in range(j0, j1 + 1):
            R[i, j] = D[i - 1, j - 1] + min(R[i - 1, j - 1], R[i - 1, j] + 0.3, R[i, j - 1] + 0.3)
    i, j = n, m; path = [(i - 1, j - 1)]
    while i > 1 or j > 1:
        c = [(R[i - 1, j - 1], i - 1, j - 1), (R[i - 1, j], i - 1, j), (R[i, j - 1], i, j - 1)]
        _, i, j = min(c); path.append((max(0, i - 1), max(0, j - 1)))
    path.reverse(); return path, D

V = set("aeıioöuüəAEIİOÖUÜƏ")
yb = sosfilt(butter(4, [300, 2500], "band", fs=sr, output="sos"), x); _h = int(HOP * sr)
ENV = 20 * np.log10(np.sqrt(np.convolve(yb ** 2, np.ones(_h) / _h, "same")[::_h]) + 1e-9)
ENV = np.convolve(ENV, np.ones(5) / 5, "same")
def refine(res, segs, split, spoken):
    """Second opinion from the syllables: find the vowel peaks of each piece, give each word as many peaks
    as it has vowels (a fast speaker can swallow one), start each word in the dip before its first peak.
    The DTW start is the prior; "sure" drops where the two disagree."""
    from scipy.signal import find_peaks
    out = []
    for (a, b), (t0, t1) in zip(split, segs):
        i0, i1 = int(t0 / HOP), int(t1 / HOP); e = ENV[i0:i1]
        pk, _ = find_peaks(e, prominence=2, distance=7)
        pk = [p for p in pk if e[p] > e.max() - 30]
        words = res[a:b]; v = [max(1, sum(c in V for c in spoken[a + k])) for k in range(len(words))]
        P = len(pk); W = len(words)
        if P < W:
            out += words; continue
        prior = [w[1] - t0 for w in words]
        INF = 1e9; C = np.full((W + 1, P + 1), INF); back = {}
        C[0, 0] = 0
        for wi in range(1, W + 1):
            for pj in range(wi, P + 1):              # word wi ends at peak pj (exclusive)
                for c in range(1, pj - (wi - 1) + 1):
                    st = pj - c
                    if C[wi - 1, st] >= INF: continue
                    s_t = 0.0 if wi == 1 else (pk[st - 1] + int(np.argmin(e[pk[st - 1]:pk[st] + 1]))) * HOP
                    cost = C[wi - 1, st] + (c - v[wi - 1]) ** 2 * (0.5 if c < v[wi - 1] else 1.0) + ((s_t - prior[wi - 1]) / 0.2) ** 2
                    if cost < C[wi, pj]:
                        C[wi, pj] = cost; back[(wi, pj)] = st
        if C[W, P] >= INF:
            out += words; continue
        pj = P; starts = []
        for wi in range(W, 0, -1):
            st = back[(wi, pj)]; starts.append(st); pj = st
        starts.reverse()
        for k, (w, st) in enumerate(zip(words, starts)):
            s_t = 0.0 if k == 0 else (pk[st - 1] + int(np.argmin(e[pk[st - 1]:pk[st] + 1]))) * HOP
            d = abs(s_t - prior[k])
            if d > 0.12 and k:   # the two disagree: keep the sound match (it was right more often on Sirr 1), mark it unsure
                s_t = prior[k]
            out.append([w[0], round(t0 + s_t, 2), w[2], round(max(0.0, 1 - d / 0.3), 2)])
    return out

out = []
for ln in range(1, len(texts) + 1):
    words = texts[ln - 1]; segs = [t["dst"] for t in tm if t["line"] == ln]
    spoken = [say.get(w.strip(".,!?;:"), w.strip(".,!?;:")) for w in words]
    refs = [espeak(s) for s in spoken]; rl = np.array([len(r) / sr for r in refs])
    k = len(segs); n = len(words); pd = np.array([b - a for a, b in segs])
    # share words over pieces: best split by length ratio
    best = None
    def splits(start, left):
        if left == 1:
            yield [(start, n)]; return
        for cut in range(start + 1, n - left + 2):
            for rest in splits(cut, left - 1):
                yield [(start, cut)] + rest
    for sp in splits(0, k):
        tot = rl.sum(); cost = 0.02 * sum(words[a - 1][-1] not in ".,!?;:" for a, _ in sp[1:]) + sum((np.log(pd[i] / pd.sum()) - np.log(rl[a:b].sum() / tot)) ** 2 for i, (a, b) in enumerate(sp))
        if best is None or cost < best[0]:
            best = (cost, sp)
    res = []
    for (a, b), (t0, t1) in zip(best[1], segs):
        y = x[int(t0 * sr):int(t1 * sr)]
        ref = np.concatenate(refs[a:b]); bounds = np.cumsum([0] + [len(r) for r in refs[a:b]]) / sr
        A = mfcc(ref, sr); B = mfcc(y, sr)
        path, D = dtw_path(A, B)
        on = onsets(y); scale = (t1 - t0) / bounds[-1]
        for wi in range(a, b):
            fi = int(bounds[wi - a] / HOP); fe = int(bounds[wi - a + 1] / HOP)
            js = [j for i, j in path if i == min(fi, len(A) - 1)]; st = js[0] * HOP if js else 0
            je = [j for i, j in path if i == min(fe, len(A) - 1)]; en = je[-1] * HOP if je else t1 - t0
            if wi == a: st = 0.0
            if wi == b - 1: en = t1 - t0
            lin = bounds[wi - a] * scale                      # where a plain stretch would put it
            near = [o * HOP for o in on if abs(o * HOP - st) <= 0.08]
            snapped = min(near, key=lambda o: abs(o - st)) if (near and wi != a) else st
            sure = 1.0 - min(1, abs(st - lin) / 0.5) * 0.5 - (0 if near or wi == a else 0.3)
            res.append([words[wi], round(t0 + snapped, 2), round(t0 + en, 2), round(max(0, sure), 2)])
    res = refine(res, segs, best[1], spoken)
    marks = next((t["marks"] for t in tm if t["line"] == ln and t.get("marks")), {})
    for r_ in res:                                             # starts set by hand (lines.json "marks", raw seconds)
        mk = marks.get(r_[0].strip(".,!?;:"))
        if mk is not None:
            t_ = min((t for t in tm if t["line"] == ln), key=lambda t: max(t["src"][0] - mk, mk - t["src"][1], 0))
            q = (mk - t_["src"][0]) / (t_["src"][1] - t_["src"][0]); r_[1] = round(t_["dst"][0] + min(1, max(0, q)) * (t_["dst"][1] - t_["dst"][0]), 2); r_[3] = 1.0
    for i in range(1, len(res)):                               # keep order, at least 80 ms per vowel of the word before
        vb = max(1, sum(c in V for c in spoken[i - 1]))
        res[i][1] = round(max(res[i][1], res[i - 1][1] + 0.08 * vb), 2)
        res[i - 1][2] = min(res[i - 1][2], res[i][1]) if res[i - 1][2] > res[i][1] else res[i - 1][2]
    out.append({"line": ln, "words": res})
json.dump(out, open(out_p, "w"), ensure_ascii=False, indent=1)
for o in out:
    print(o["line"], " ".join(f"{w}@{s:.2f}({c})" for w, s, _, c in o["words"]))

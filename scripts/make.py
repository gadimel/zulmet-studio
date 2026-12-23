#!/usr/bin/env python3
"""Zülmət: from Elcan's phone recording to the finished video, in three steps.

  python3 scripts/make.py lines  episodes/<ep>.json <recording.m4a>
      converts the recording into voice/<ep>-raw.wav (voice/ is git-ignored: his voice never goes to the
      public repo), lists the speech pieces, flags likely retakes (a piece that sounds like the start of a later
      one) and writes a draft voice/<ep>-lines.json. CHECK AND FIX THE DRAFT BY HAND before the next step.

  python3 scripts/make.py voice  episodes/<ep>.json
      edit_voice.py (cut, pauses, 1.15x speed) -> voice_chain.py (voice D, --lowfix auto) -> align_words.py
      (caption word times) -> fit_voice.py (scenes and captions written into the episode file).
      Prints the words whose timing is least sure: name them to Elcan.

  nohup python3 scripts/make.py video episodes/<ep>.json > out/<ep>.log 2>&1 &
      renders in parallel time ranges (--jobs, default 3; about 30-40 min for a 50 s video on 4 cores),
      then joins them, mixes the sound at -14 LUFS, runs check.py and writes
      out/<ep>/zulmet-<ep>.mp4 (1080x1920) and zulmet-<ep>-telefon.mp4 (720 p). Run it in the background:
      a tool call can time out long before the render ends. Run it again after a stop: finished ranges are kept.
      `python3 scripts/make.py status episodes/<ep>.json` shows where it is.
      --range a-b renders only that stretch (seconds) into out/<ep>/test-a-b.mp4, for a quick look.

  python3 scripts/make.py post   episodes/<ep>.json
      the Reels cover out/<ep>/zulmet-<ep>-qapaq.jpg (make_cover.py, frame at 1.33 s, title from "post".cover_title)
      and the caption out/<ep>/zulmet-<ep>-aciqlama.txt (make_post.py). Both are proposals for Elcan.
"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scripts"
PY = sys.executable

def run(*a, **k):
    print("+", " ".join(map(str, a)), flush=True)
    subprocess.run([str(x) for x in a], check=True, **k)

def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default

def ep_paths(ep):
    ep = Path(ep).resolve(); sid = ep.stem
    v = ROOT / "voice"; v.mkdir(exist_ok=True)
    return ep, sid, v

def cmd_lines(ep, rec):
    import numpy as np, soundfile as sf
    from scipy.signal import butter, sosfilt
    ep, sid, v = ep_paths(ep)
    raw = v / f"{sid}-raw.wav"
    run("ffmpeg", "-loglevel", "error", "-y", "-i", rec, "-ac", "1", "-ar", "48000", "-c:a", "pcm_f32le", raw)
    x, sr = sf.read(raw); print(f"recording {len(x)/sr:.1f} s, peak {abs(x).max():.3f}")
    y = sosfilt(butter(4, [250, 4000], "band", fs=sr, output="sos"), x); h = 480
    e = 20 * np.log10(np.sqrt(np.convolve(y ** 2, np.ones(h) / h, "same")[::h]) + 1e-9); fl = np.percentile(e, 10)
    idx = np.where(e > fl + 14)[0]; runs = []; s = p = idx[0]
    for i in idx[1:]:
        if i - p > 25: runs.append((s, p)); s = i
        p = i
    runs.append((s, p)); runs = [(a / 100, (b + 1) / 100) for a, b in runs if b - a > 15]
    # retakes: MFCC of each piece's first second against the start of the next pieces
    sys.path.insert(0, str(S)); import align_words_lib as A
    starts = [A.mfcc(x[int(a * sr):int(min(b, a + 1.2) * sr)], sr) for a, b in runs]
    full = [A.mfcc(x[int(a * sr):int(b * sr)], sr) for a, b in runs]
    retake = set()
    for i in range(len(runs)):
        for j in range(i + 1, min(len(runs), i + 4)):
            if A.sub_dtw(starts[i], full[j]) < 2.95:
                retake.add(i); print(f"  piece {i+1} ({runs[i][0]:.2f}-{runs[i][1]:.2f}) sounds like the start of piece {j+1}: probably a first take")
                break
    e_ = json.load(open(ep)); V = set("aeıioöuüəAEIİOÖUÜƏ")
    texts = [" ".join(w for w, _ in e_["character"]["caption"])]
    for sc in e_["scenes"]:
        t = " ".join(w for w, _ in sc["caption"])
        if sc.get("second_shot"): texts[-1] += " " + t
        else: texts.append(t)
    print("\nexpected lines (vowels ~ syllables):")
    for n, t in enumerate(texts, 1): print(f"  {n:2d} [{sum(c in V for c in t):3d}] {t}")
    print("\nspeech pieces (gaps over 0.25 s split them):")
    for i, (a, b) in enumerate(runs, 1): print(f"  {i:2d} {a:6.2f}-{b:6.2f} ({b-a:4.2f} s){'  RETAKE?' if i-1 in retake else ''}")
    # draft: best fit of the pieces to the lines by length (about 5.6 vowels a second for Elcan);
    # first takes, very short or quiet pieces (breaths, clicks, a word said aside) may be left out
    pk = [e[int(a_ * 100):int(b_ * 100)].max() for a_, b_ in runs]; med = float(np.median(pk))
    vow = [sum(c in V for c in t) for t in texts]; P, L = len(runs), len(texts); INF = 1e18
    def skip_cost(i):
        d = runs[i][1] - runs[i][0]
        return 0.2 if (i in retake or pk[i] < med - 12 or d < 0.45) else (1.5 if d < 1.2 else 6.0)
    C = [[INF] * (L + 1) for _ in range(P + 1)]; back = {}; C[0][0] = 0
    for i in range(P + 1):
        for k in range(L + 1):
            if C[i][k] >= INF: continue
            if i < P and C[i][k] + skip_cost(i) < C[i + 1][k]:
                C[i + 1][k] = C[i][k] + skip_cost(i); back[(i + 1, k)] = (i, k, None)
            if k < L:
                for j in range(i + 1, P + 1):
                    grp = range(i, j)
                    if any(g in retake for g in grp): break
                    sp = sum(runs[g][1] - runs[g][0] for g in grp)
                    gaps = [runs[g][0] - runs[g - 1][1] for g in range(i + 1, j)]
                    c = 4 * np.log(sp / (vow[k] / 5.6)) ** 2 + sum(max(0, gp - 0.7) * 6 for gp in gaps)
                    if C[i][k] + c < C[j][k + 1]:
                        C[j][k + 1] = C[i][k] + c; back[(j, k + 1)] = (i, k, (i, j))
    st = (P, L); groups = []; dropped = []
    while st != (0, 0):
        i, k, g = back[st]
        if g: groups.append(runs[g[0]:g[1]])
        else: dropped.append(i)
        st = (i, k)
    groups.reverse()
    for i in sorted(dropped): print(f"  left out piece {i+1} ({runs[i][0]:.2f}-{runs[i][1]:.2f})")
    draft = [{"line": n, "src": [round(g[0][0] - 0.2, 2), round(g[-1][1] + 0.25, 2)]} for n, g in enumerate(groups, 1)]
    for d_, g in zip(draft, groups):
        sp = sum(b_ - a_ for a_, b_ in g); print(f"  line {d_['line']:2d}: {d_['src'][0]:6.2f}-{d_['src'][1]:6.2f}  speech {sp:4.1f} s for {vow[d_['line']-1]} vowels")
    for n in range(len(draft) - 1):   # ranges must not overlap the next line's first piece
        draft[n]["src"][1] = round(min(draft[n]["src"][1], (groups[n][-1][1] + groups[n + 1][0][0]) / 2), 2)
        draft[n + 1]["src"][0] = round(max(draft[n + 1]["src"][0], (groups[n][-1][1] + groups[n + 1][0][0]) / 2), 2)
    out = v / f"{sid}-lines.json"; json.dump(draft, open(out, "w"), indent=1)
    print(f"\ndraft written: {out}  ({len(draft)} lines for {len(texts)} expected)")
    print("Check it against the durations above: a line's length should fit its syllables (about 5-6 per second),\n"
          "a first wrong take or a word said aside must fall outside every range. Fix by hand, then run `voice`.")

def cmd_voice(ep):
    ep, sid, v = ep_paths(ep)
    raw, lines = v / f"{sid}-raw.wav", v / f"{sid}-lines.json"
    edited, timing, voice, words = v / f"{sid}-edited.wav", v / f"{sid}-timing.json", v / f"{sid}-voice.wav", v / f"{sid}-words.json"
    run(PY, S / "edit_voice.py", raw, lines, edited, timing, "--denoise", arg("--denoise", "0.06"), "--speed", arg("--speed", "1.15"))
    run(PY, S / "voice_chain.py", edited, voice, "--lowfix", arg("--lowfix", "auto"))
    e = json.load(open(ep))
    e["voice"] = {"file": os.path.relpath(voice, ep.parent), "at": 0.0, "gain": 0, "speed": float(arg("--speed", "1.15")),
                  "note": "Elcan's recording, voice D (scripts/make.py voice)"}
    json.dump(e, open(ep, "w"), ensure_ascii=False, indent=1)
    run(PY, S / "align_words.py", ep, edited, timing, words)
    run(PY, S / "fit_voice.py", ep, timing, words)
    W = json.load(open(words)); unsure = sorted((w for L in W for w in L["words"]), key=lambda w: w[3])[:8]
    print("\nleast sure caption times (name them to Elcan):", ", ".join(f"{w[0]} {w[1]:.2f} s" for w in unsure if w[3] < 0.6))

def ranges_for(ep, jobs):
    d = json.load(open(ep))["duration"]; step = d / jobs
    return [(round(k * step, 2), round((k + 1) * step, 2) if k < jobs - 1 else 999) for k in range(jobs)]

def cmd_video(ep):
    ep, sid, v = ep_paths(ep)
    od = ROOT / "out" / sid; od.mkdir(parents=True, exist_ok=True)
    if arg("--range"):
        a, b = arg("--range").split("-")
        env = dict(os.environ, RANGES=f"{a}-{b}"); t = od / f"test-{a}-{b}.mp4"
        run(PY, S / "ink_render.py", ep, t, env=env)
        part = t.with_suffix(".part0.mp4"); fin = od / f"test-{a}-{b}-final.mp4"
        run("ffmpeg", "-loglevel", "error", "-y", "-i", part, "-ss", a, "-t", str(float(b) - float(a)), "-i", t.with_suffix(".wav"),
            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-c:a", "aac", "-shortest", fin)
        print("test clip:", fin); return
    jobs = int(arg("--jobs", "3")); procs = []
    rs = ranges_for(ep, jobs)
    for k, (a, b) in enumerate(rs):
        o = od / f"r{k}.mp4"; log = od / f"r{k}.log"
        if o.with_suffix(".part0.mp4").exists() and log.exists() and "parts done" in log.read_text():
            print(f"range {k} ({a}-{b}) already done"); continue
        env = dict(os.environ, RANGES=f"{a}-{b}")
        procs.append(subprocess.Popen([PY, str(S / "ink_render.py"), str(ep), str(o)], env=env, stdout=open(log, "w"), stderr=subprocess.STDOUT))
        print(f"range {k} ({a}-{b}) started, log {log}", flush=True)
    while any(p.poll() is None for p in procs):
        time.sleep(30); print(time.strftime("%H:%M:%S"), status_line(od, len(rs)), flush=True)
    if any(p.returncode for p in procs):
        raise SystemExit("a range failed: read out/<ep>/r*.log, fix, run again (finished ranges are kept)")
    lst = od / "list.txt"; lst.write_text("".join(f"file 'r{k}.part0.mp4'\n" for k in range(len(rs))))
    final = od / f"zulmet-{sid}.mp4"; phone = od / f"zulmet-{sid}-telefon.mp4"
    run("ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", od / "r0.wav",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-crf", "19",
        "-maxrate", "9M", "-bufsize", "18M", "-preset", "slow", "-movflags", "+faststart",
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-shortest", final)
    run(PY, S / "check.py", final)
    run("ffmpeg", "-loglevel", "error", "-y", "-i", final, "-vf", "scale=720:-2", "-c:v", "libx264", "-profile:v", "main",
        "-pix_fmt", "yuv420p", "-crf", "24", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", phone)
    print("DONE", final, phone)

def cmd_post(ep):
    ep, sid, v = ep_paths(ep); od = ROOT / "out" / sid; e = json.load(open(ep))
    n = "".join(ch for ch in sid.split("-")[1] if ch.isdigit()).lstrip("0") if "-" in sid else "1"
    run(PY, S / "make_cover.py", od / f"zulmet-{sid}.mp4", od / f"zulmet-{sid}-qapaq.jpg", "--sirr", arg("--sirr", n),
        "--title", e["post"]["cover_title"], "--at", arg("--at", "1.33"))
    run(PY, S / "make_post.py", ep, od / f"zulmet-{sid}-aciqlama.txt")

def status_line(od, n):
    out = []
    for k in range(n):
        log = od / f"r{k}.log"; t = log.read_text().strip().splitlines()[-1:] if log.exists() else ["not started"]
        out.append(f"r{k}: {t[0] if t else '...'}")
    return " | ".join(out)

def cmd_status(ep):
    ep, sid, v = ep_paths(ep); od = ROOT / "out" / sid
    n = len(list(od.glob("r*.log"))); print(status_line(od, n))
    if (od / f"zulmet-{sid}-telefon.mp4").exists(): print("finished:", od / f"zulmet-{sid}.mp4")

if __name__ == "__main__":
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    c = sys.argv[1]
    if c == "lines": cmd_lines(sys.argv[2], sys.argv[3])
    elif c == "voice": cmd_voice(sys.argv[2])
    elif c == "video": cmd_video(sys.argv[2])
    elif c == "status": cmd_status(sys.argv[2])
    elif c == "post": cmd_post(sys.argv[2])
    else: raise SystemExit(__doc__)

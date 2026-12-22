#!/usr/bin/env python3
"""Check a rendered episode and make its cover + a contact sheet of frames to look at.

usage: check.py <episode.json> <workdir> <video.mp4>
Writes <workdir>/report.json, cover.jpg (frame for the platform cover) and sheet.jpg.
Exit code 1 when a hard rule fails.
"""
import json, re, subprocess, sys
from pathlib import Path

ep = json.loads(Path(sys.argv[1]).read_text())
wd, mp4 = Path(sys.argv[2]), Path(sys.argv[3])
timing = json.loads((wd / "timing.json").read_text())

probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                                  capture_output=True, text=True).stdout)
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
dur = float(probe["format"]["duration"])
lufs_out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
m = re.findall(r"I:\s+(-?[\d.]+) LUFS", lufs_out)
lufs = float(m[-1]) if m else None

words = sum(len(l["text"].split()) for l in ep["lines"])
problems, notes = [], []
if (int(v["width"]), int(v["height"])) != (1080, 1920):
    problems.append("size is not 1080x1920")
if not 20 <= dur <= 60:
    problems.append(f"length {dur:.1f}s is outside 20-60 s")
if lufs is None or not -16.5 <= lufs <= -12.5:
    problems.append(f"loudness {lufs} LUFS, want about -14")
if len(ep["lines"][0]["text"].split()) > 7:
    problems.append("first line (the hook) is longer than 7 words")
if timing.get("fallback") or timing.get("engine") == "espeak":
    notes.append("voice engine: espeak (offline). The neural voice (edge/azure) sounds far more natural.")

# cover: the frame right after the reveal line starts (eyes open, a caption on screen)
cov_t = next((l["t0"] + 0.6 for l in timing["lines"] if l.get("fx") == "reveal"), 3.0)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{cov_t:.2f}", "-i", str(mp4), "-frames:v", "1",
                "-q:v", "2", str(wd / "cover.jpg")], check=True)
# contact sheet: 8 frames across the video
times = [dur * k / 9 for k in range(1, 9)]
for k, t in enumerate(times):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", "scale=270:480", str(wd / f"_s{k}.png")], check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + sum([["-i", str(wd / f"_s{k}.png")] for k in range(8)], []) +
               ["-filter_complex", "".join(f"[{k}]" for k in range(8)) + "xstack=inputs=8:layout=" +
                "|".join(f"{(k % 4) * 270}_{(k // 4) * 480}" for k in range(8)), "-q:v", "3", str(wd / "sheet.jpg")],
               check=True)
for k in range(8):
    (wd / f"_s{k}.png").unlink()

report = {"id": ep["id"], "duration_s": round(dur, 2), "lufs": lufs, "words": words,
          "words_per_s": round(words / max(1, timing["lines"][-1]["t1"] - timing["lines"][0]["t0"]), 2),
          "voice_engine": timing.get("fallback") or timing.get("engine"), "problems": problems, "notes": notes,
          "ok": not problems}
(wd / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
print(json.dumps(report, ensure_ascii=False, indent=1))
sys.exit(0 if not problems else 1)

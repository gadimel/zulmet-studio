#!/usr/bin/env python3
"""Check a rendered Zülmət video before it is sent anywhere.

usage: check.py <video.mp4> [outdir]
Hard rules (exit code 1 when one fails): 1080x1920, H.264 with pixel format yuv420p (phones such as
Android cannot play yuv444p / High 4:4:4), AAC audio, 8-90 s, loudness about -14 LUFS.
Also writes <outdir>/sheet.jpg (12 frames across the video) and <outdir>/report.json.
"""
import json, re, subprocess, sys
from pathlib import Path

mp4 = Path(sys.argv[1]); wd = Path(sys.argv[2]) if len(sys.argv) > 2 else mp4.parent / (mp4.stem + "-check")
wd.mkdir(parents=True, exist_ok=True)
probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(mp4)],
                                  capture_output=True, text=True).stdout)
v = next(s for s in probe["streams"] if s["codec_type"] == "video")
a = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
dur = float(probe["format"]["duration"])
m = re.findall(r"I:\s+(-?[\d.]+) LUFS", subprocess.run(["ffmpeg", "-hide_banner", "-i", str(mp4), "-af", "ebur128",
                                                        "-f", "null", "-"], capture_output=True, text=True).stderr)
lufs = float(m[-1]) if m else None
problems = []
if (int(v["width"]), int(v["height"])) != (1080, 1920):
    problems.append(f"size {v['width']}x{v['height']}, want 1080x1920")
if v.get("codec_name") != "h264":
    problems.append(f"video codec {v.get('codec_name')}, want h264")
if v.get("pix_fmt") != "yuv420p":
    problems.append(f"pixel format {v.get('pix_fmt')}, want yuv420p (phones can't play it otherwise)")
if "4:4:4" in str(v.get("profile", "")) or "10" in str(v.get("profile", "")):
    problems.append(f"H.264 profile {v.get('profile')}, want High/Main")
if not a or a.get("codec_name") != "aac":
    problems.append("audio is missing or not AAC")
if not 8 <= dur <= 90:
    problems.append(f"length {dur:.1f}s is outside 8-90 s")
if lufs is None or not -16.5 <= lufs <= -12.5:
    problems.append(f"loudness {lufs} LUFS, want about -14")
times = [dur * (k + 0.5) / 12 for k in range(12)]
for k, t in enumerate(times):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                    "-vf", "scale=270:480", str(wd / f"_s{k}.png")], check=True)
subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + sum([["-i", str(wd / f"_s{k}.png")] for k in range(12)], []) +
               ["-filter_complex", "".join(f"[{k}]" for k in range(12)) + "xstack=inputs=12:layout=" +
                "|".join(f"{(k % 6) * 270}_{(k // 6) * 480}" for k in range(12)), "-q:v", "3", str(wd / "sheet.jpg")],
               check=True)
for k in range(12):
    (wd / f"_s{k}.png").unlink()
report = {"file": mp4.name, "duration_s": round(dur, 2), "pix_fmt": v.get("pix_fmt"), "profile": v.get("profile"),
          "lufs": lufs, "problems": problems, "ok": not problems}
(wd / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
print(json.dumps(report, ensure_ascii=False, indent=1))
sys.exit(0 if not problems else 1)

#!/usr/bin/env python3
"""Voice samples with Gemini TTS + the entity timbre. usage: samples_gemini.py <outdir>"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from tts_gemini import gemini_tts
cfg = json.loads((ROOT / "samples" / "voices_gemini.json").read_text())
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
def sh(*a): subprocess.run(a, check=True, capture_output=True)
for v in cfg["variants"]:
    raw = out / f"_{v['id']}_raw.wav"
    try:
        gemini_tts(cfg["text"], raw, v["voice"], cfg["style"], cfg["model"])
    except Exception as e:
        print(v["id"], "FAILED", e); continue
    fx = cfg["fx"][v["fx"]]
    d = out / f"_{v['id']}.wav"; sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-ar", "48000", "-ac", "1", str(d))
    layers = []
    main = out / f"_{v['id']}_m.wav"
    sh("sox", str(d), str(main), *(["pitch", str(fx["pitch"])] if fx["pitch"] else []), "bass", "+4", "120")
    layers.append(main)
    if fx["sub_db"] is not None:
        s = out / f"_{v['id']}_s.wav"; sh("sox", str(d), str(s), "pitch", "-1200", "lowpass", "600", "gain", str(fx["sub_db"])); layers.append(s)
    if fx["whisper_db"] is not None:
        w = out / f"_{v['id']}_w.wav"; sh("sox", str(d), str(w), "highpass", "2500", "gain", str(fx["whisper_db"]), "delay", "0.01"); layers.append(w)
    mix = out / f"_{v['id']}_x.wav"
    sh("sox", "-G", "-m", *map(str, layers), str(mix)) if len(layers) > 1 else sh("cp", str(main), str(mix))
    fin = out / f"_{v['id']}_f.wav"
    sh("sox", str(mix), "-c", "2", str(fin), "gain", "-6", "reverb", str(fx["reverb"]), "55", "80", "100", "8", "norm", "-1")
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(fin), "-b:a", "192k", str(out / f"voice-{v['id']}.mp3"))
    for f in out.glob(f"_{v['id']}*"): f.unlink()
    print(v["id"], "ok")

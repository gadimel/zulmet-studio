#!/usr/bin/env python3
"""Make look stills (free AI images) and voice samples for choosing a style.
usage: samples.py <outdir> [looks|voices|all]   — needs open internet (GitHub Actions)."""
import asyncio, json, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
what = sys.argv[2] if len(sys.argv) > 2 else "all"
report = {"looks": [], "voices": []}

def sh(*a):
    subprocess.run(a, check=True, capture_output=True)

if what in ("all", "looks"):
    cfg = json.loads((ROOT / "samples" / "looks.json").read_text())
    for lk in cfg["looks"]:
        for seed in cfg["seeds"]:
            prompt = lk["prompt"] + ", " + cfg["common"]
            url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) +
                   f"?width=1080&height=1920&seed={seed}&model=flux&nologo=true&enhance=false")
            dst = out / f"look-{lk['id']}-{seed}.jpg"
            ok, err = False, ""
            for attempt in range(4):
                try:
                    data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "zulmet-studio"}), timeout=180).read()
                    if len(data) > 20000:
                        dst.write_bytes(data); ok = True; break
                    err = f"small response {len(data)}"
                except Exception as e:
                    err = str(e)
                time.sleep(8 * (attempt + 1))
            report["looks"].append({"id": lk["id"], "seed": seed, "ok": ok, "err": None if ok else err})
            print("look", lk["id"], seed, ok, err if not ok else "")

if what in ("all", "voices"):
    import edge_tts
    cfg = json.loads((ROOT / "samples" / "voices.json").read_text())
    for v in cfg["variants"]:
        mp3 = out / f"_{v['id']}.mp3"
        async def go():
            await edge_tts.Communicate(cfg["text"], v["voice"], rate=v["rate"], pitch=v["pitch"]).save(str(mp3))
        asyncio.run(go())
        dry = out / f"_{v['id']}.wav"
        sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "48000", "-ac", "1", str(dry))
        layers = [dry]
        main = out / f"_{v['id']}_main.wav"
        sh("sox", "-G", str(dry), str(main), *v["chain"][:v["chain"].index("reverb")] if "reverb" in v["chain"] else v["chain"]) if v["chain"] else sh("cp", str(dry), str(main))
        mix_in = [main]
        if v.get("double"):
            sub = out / f"_{v['id']}_sub.wav"
            sh("sox", "-G", str(dry), str(sub), "pitch", "-1200", "lowpass", "700", "gain", "-7")
            mix_in.append(sub)
        if v.get("whisper"):
            wh = out / f"_{v['id']}_wh.wav"
            # breathy layer: high band of the voice, tremolo, a few ms later
            sh("sox", "-G", str(dry), str(wh), "highpass", "2200", "tremolo", "28", "40", "gain", "-4", "delay", "0.012")
            mix_in.append(wh)
        mixed = out / f"_{v['id']}_mix.wav"
        if len(mix_in) > 1:
            sh("sox", "-G", "-m", *map(str, mix_in), str(mixed))
        else:
            sh("cp", str(mix_in[0]), str(mixed))
        post = v["chain"][v["chain"].index("reverb"):] if "reverb" in v["chain"] else []
        final = out / f"voice-{v['id']}.wav"
        sh("sox", "-G", str(mixed), "-c", "2", str(final), "gain", "-6", *post, "norm", "-1")
        sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(final), "-b:a", "192k", str(out / f"voice-{v['id']}.mp3"))
        final.unlink()
        for f in out.glob(f"_{v['id']}*"):
            f.unlink()
        report["voices"].append({"id": v["id"], "name": v["name"], "ok": True})
        print("voice", v["id"], "ok")

(out / "samples-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))

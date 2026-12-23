#!/usr/bin/env python3
"""Zülmət's voice: Azerbaijani TTS line by line, then the entity's processing chain.

Engines (style/style.json -> voice.engine):
  edge    Microsoft neural voice az-AZ-BabekNeural via the free `edge-tts` package (needs internet).
  azure   Same voice through the official Azure Speech free tier (needs AZURE_SPEECH_KEY + AZURE_SPEECH_REGION).
  espeak  Offline fallback (espeak-ng, Azerbaijani). Robotic base, the processing chain hides most of it.

Output: <out>/voice.wav (48 kHz stereo, processed) and <out>/timing.json
(per line start/end and per word start/end in seconds, used for captions and effects).
"""
import argparse, asyncio, json, os, re, subprocess, sys, tempfile, wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SR = 48000


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(map(str, cmd)) + "\n" + r.stderr[-2000:])
    return r


def read_wav(path):
    import soundfile as sf
    a, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return a, sr


def dur(path):
    a, sr = read_wav(path)
    return len(a) / sr


# ---------- raw TTS -------------------------------------------------------

def tts_edge(text, out_wav, vcfg):
    import edge_tts

    async def go():
        com = edge_tts.Communicate(text, vcfg.get("edge_voice", "az-AZ-BabekNeural"),
                                   rate=vcfg.get("edge_rate", "-18%"), pitch=vcfg.get("edge_pitch", "-12Hz"),
                                   boundary="WordBoundary")
        audio, words = bytearray(), []
        async for ch in com.stream():
            if ch["type"] == "audio":
                audio += ch["data"]
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "t0": ch["offset"] / 1e7,
                              "t1": (ch["offset"] + ch["duration"]) / 1e7})
        return bytes(audio), words

    audio, words = asyncio.run(go())
    mp3 = out_wav.with_suffix(".mp3")
    mp3.write_bytes(audio)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(out_wav)])
    return words


def tts_azure(text, out_wav, vcfg):
    import urllib.request
    key, region = os.environ["AZURE_SPEECH_KEY"], os.environ["AZURE_SPEECH_REGION"]
    ssml = (f"<speak version='1.0' xml:lang='az-AZ'><voice name='{vcfg.get('edge_voice','az-AZ-BabekNeural')}'>"
            f"<prosody rate='{vcfg.get('edge_rate','-18%')}' pitch='{vcfg.get('edge_pitch','-12Hz')}'>{text}</prosody></voice></speak>")
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                                 data=ssml.encode(), method="POST",
                                 headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                                          "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm"})
    out_wav.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return None  # word times estimated below


def tts_espeak(text, out_wav, vcfg, whisper=False):
    voice = vcfg.get("espeak_voice", "az") + ("+whisper" if whisper else "")
    tmp = out_wav.with_suffix(".raw.wav")
    run(["espeak-ng", "-v", voice, "-s", str(vcfg.get("espeak_speed", 112)), "-p", str(vcfg.get("espeak_pitch", 28)),
         "-a", "160", "-g", "2", "-w", str(tmp), text])
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-ar", str(SR), "-ac", "1", str(out_wav)])
    return None


# ---------- helpers ----------------------------------------------------------

def speech_bounds(wav):
    """Start/end of the voiced part (energy threshold)."""
    a, sr = read_wav(wav)
    x = np.abs(a[:, 0])
    win = int(sr * 0.02)
    env = np.convolve(x, np.ones(win) / win, mode="same")
    thr = max(env.max() * 0.04, 1e-4)
    idx = np.where(env > thr)[0]
    if len(idx) == 0:
        return 0.0, len(x) / sr
    return idx[0] / sr, idx[-1] / sr


def estimate_words(text, t0, t1):
    """Split [t0,t1] over the words by vowel count (syllables), for engines without word times."""
    words = text.split()
    vow = "aıoueəiöüAIOUEƏİÖÜ"
    w8 = [max(1, sum(c in vow for c in w)) + 0.3 for w in words]
    tot = sum(w8)
    out, t = [], t0
    for w, k in zip(words, w8):
        d = (t1 - t0) * k / tot
        out.append({"w": w, "t0": round(t, 3), "t1": round(t + d, 3)})
        t += d
    return out


def entity_chain(dry, out, vcfg, workdir, whisper_wav=None):
    """The entity's sound: pitched-down main voice + sub-octave + whisper double, grit, dark room."""
    p = vcfg.get("process", {})
    main = workdir / "l_main.wav"; sub = workdir / "l_sub.wav"; wh = workdir / "l_wh.wav"
    run(["sox", str(dry), str(main), "pitch", str(p.get("pitch_cents", -330)), "rate", str(SR),
         "bass", "+5", "120", "equalizer", "2800", "1.2q", "+2"])
    run(["sox", str(dry), str(sub), "pitch", str(p.get("sub_cents", -1200)), "rate", str(SR),
         "lowpass", "700", "gain", str(p.get("sub_gain_db", -7))])
    src_wh = whisper_wav if whisper_wav else dry
    run(["sox", str(src_wh), str(wh), "pitch", str(p.get("whisper_cents", -150)), "rate", str(SR),
         "highpass", "1800", "gain", str(p.get("whisper_gain_db", -13)), "delay", "0.018"])
    mixed = workdir / "l_mix.wav"
    run(["sox", "-G", "-m", str(main), str(sub), str(wh), str(mixed)])
    run(["sox", "-G", str(mixed), "-c", "2", str(out), "gain", "-9",
         "overdrive", str(p.get("grit", 3)), "40",
         "compand", "0.01,0.25", "-60,-60,-30,-18,-10,-8,0,-6", "-4", "-90", "0.05",
         "reverb", str(p.get("reverb", 38)), "55", "85", "100", "8", "0",
         "highpass", "55", "norm", "-2"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("out")
    ap.add_argument("--engine", default=None)
    args = ap.parse_args()
    ep = json.loads(Path(args.episode).read_text())
    style = json.loads((ROOT / "style" / "style.json").read_text())
    vcfg = style["voice"]
    engine = args.engine or os.environ.get("ZULMET_VOICE_ENGINE") or vcfg.get("engine", "edge")
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    wd = Path(tempfile.mkdtemp(prefix="zv_"))

    lead = style["timing"].get("lead_in", 1.2)
    pieces, timing, t = [], {"engine": engine, "lines": []}, lead
    asked = engine
    for i, ln in enumerate(ep["lines"]):
        text = ln["text"]
        dry = wd / f"dry{i}.wav"
        words = None
        try:
            if engine == "edge":
                words = tts_edge(text, dry, vcfg)
            elif engine == "azure":
                words = tts_azure(text, dry, vcfg)
            else:
                tts_espeak(text, dry, vcfg)
        except Exception as e:  # network or service problem -> offline fallback, recorded
            print(f"[voice] {engine} failed on line {i}: {e}; using espeak", file=sys.stderr)
            timing["fallback"] = "espeak"
            engine = "espeak"  # stay offline for the remaining lines
            words = None
            tts_espeak(text, dry, vcfg)
        whisper = None
        if (timing.get("fallback") or engine) == "espeak":
            whisper = wd / f"wh{i}.wav"
            tts_espeak(text, whisper, vcfg, whisper=True)
        wet = wd / f"wet{i}.wav"
        entity_chain(dry, wet, vcfg, wd, whisper)
        d = dur(wet)
        s0, s1 = speech_bounds(dry)
        shift = 0.018  # processing delay is tiny; reverb tail is after s1
        if words:
            # edge times are relative to the start of the dry clip
            words = [{"w": w["w"], "t0": round(t + w["t0"] + shift, 3), "t1": round(t + w["t1"] + shift, 3)} for w in words]
        else:
            words = estimate_words(text, t + s0, t + s1)
        timing["lines"].append({"i": i, "text": text, "fx": ln.get("fx"), "t0": round(t + s0, 3),
                                "t1": round(t + s1, 3), "words": words})
        pieces.append((t, wet))
        t += s1 + ln.get("pause", 0.7)
    total = t + style["timing"].get("tail", 1.5)
    timing["duration"] = round(total, 3)

    # place pieces on one timeline
    buf = np.zeros((int(total * SR) + SR, 2), dtype=np.float32)
    for st, w in pieces:
        a, sr = read_wav(w)
        if a.shape[1] == 1:
            a = np.repeat(a, 2, axis=1)
        i0 = int(st * SR)
        n = min(len(a), len(buf) - i0)
        buf[i0:i0 + n] += a[:n]
    buf = buf[: int(total * SR)]
    buf /= max(1e-6, np.abs(buf).max()) / 0.89
    import soundfile as sf
    sf.write(str(out / "voice.wav"), buf, SR, subtype="PCM_16")
    (out / "timing.json").write_text(json.dumps(timing, ensure_ascii=False, indent=1))
    print(f"voice ok: {asked}{' (fallback espeak)' if timing.get('fallback') else ''}, {total:.1f}s")


if __name__ == "__main__":
    main()

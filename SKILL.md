---
name: zulmet-video
description: Use when making, writing or checking a "Zülmət" short video — the Azerbaijani page where a dark hooded entity in front of a black eclipse reveals one "secret of life" per video (TikTok, Reels, Shorts, 9:16). Covers the character bible, how to write an episode script in Azerbaijani, and how to render it with this folder's scripts so every video keeps the same look, voice, sound and captions.
---

# Zülmət — format bible and production

Zülmət is a page of its own. It has nothing to do with Gadimel or any other brand: no Gadimel name,
logo, link, repo or account in any video, caption or file.

## 1. The character (fixed, never change in a single episode)

- **Who:** Zülmət, an ancient dark entity. It has watched people "for a thousand years" and tells
  one uncomfortable truth about life per video. Calm, slow, certain. Never shouts. Unsettling, not gory.
- **Look:** a tall hooded figure made of black smoke, standing in front of a black **eclipse** with a
  cold silver corona and a thin blood-red inner edge. Inside the hood only darkness and two ember
  eyes with vertical slit pupils, slanted (angry). A thin ember crack of a mouth glows only when it
  speaks. Smoke drips from its edges and rises.
- **Place:** an old stone chamber in near darkness. Three candles in front (two left/right, one small
  right), rising embers and grey ash, ground fog, faint cold light from behind.
- **Palette:** void black-blue, fog grey-blue, corona silver, ember orange eyes, candle amber, blood red
  for emphasis. Stored in `style/style.json` → `palette`.
- **Voice:** Azerbaijani male neural voice `az-AZ-BabekNeural`, slowed (-18 %) and lowered, then the
  entity chain: main voice −330 cents, a sub-octave layer, a whisper double, light grit, a dark room
  reverb. Offline fallback: espeak-ng Azerbaijani through the same chain (sounds more robotic).
- **Sound:** synthesised dark drone in A (55 Hz) with wind and sub rumble, ducked under the voice.
  Story beats get stings: hook = swell + deep boom + metal hit, name = boom, reveal = two heartbeats,
  accent = soft boom + shimmer, end = swell + final boom and a cut to black. Master −14 LUFS.
- **On screen:** top header "Z Ü L M Ə T" and "SİRR · N" (red). Word-by-word captions in Noto Serif
  Display at 70 % height, emphasised words in blood red with ember glow. Effects: eyes open at 0.3 s,
  glitch tear on hook/name/end, slow push-in, shake + corona flare + red flash on stings, random blinks,
  film grain, light chromatic aberration. End card: wordmark + the episode's `end_line`.

## 2. Writing an episode (the only part that changes)

Make `episodes/epNNN.json` (copy `episodes/ep001.json`):

```json
{"id": "ep002", "number": 2, "title": "SİRR · 2", "topic": "...",
 "lines": [{"text": "...", "pause": 0.8, "fx": "hook"}, ...],
 "emphasis": ["exact", "words"], "end_line": "Növbəti sirr tezliklə"}
```

Structure (8–11 lines, 35–48 s, about 45–60 words):
1. **Hook** (`fx: hook`), 3–7 words, a line that stops the scroll and promises something hidden.
   e.g. "Bunu sənə heç kim deməyəcək." / "Bu gün sənə bir sirr açacağam."
2. **Who speaks** (optional after episode 1, `fx: name`): "Mən Zülmətəm."
3. **Set-up** 1–2 lines: what people believe or do.
4. **Reveal** (`fx: reveal`): "Və gördüyüm ən böyük sirr budur." or a variation.
5. **The secret** in 2–4 short lines, the last one with `fx: accent`.
6. **The turn**: one short instruction or image (`fx: accent`), e.g. "Onları burax."
7. **Outro** (`fx: outro`): a hook for the next video ("Növbəti sirri yalnız qalanlara deyəcəyəm.").

Rules:
- Correct literary Azerbaijani (ə, ı, ğ, ş, ç, ö, ü). Short sentences, 3–9 words. Full stops between
  sentences; no "...", dashes or emoji in `text`. Numbers in words.
- One idea per video. Real, useful life insight (time, fear, regret, people, habits, attention,
  loneliness, choices) told darkly. Not a horoscope, not fortune telling, not fake facts.
- Safe bounds: no self-harm or suicide themes, no threats to the viewer, no real people, no medical,
  money or legal claims stated as fact, no religion mocking, nothing sexual, nothing for children to fear.
  Unsettling tone is the style; the message underneath is caring.
- `emphasis`: 4–7 exact words (as written, punctuation ignored) shown in red.
- `pause`: 0.5–1.1 s normally, 1.4–1.8 after the outro.
- Keep the hook, reveal and outro formula; vary the wording so videos don't repeat.

## 3. Rendering

Needs Linux with apt (Claude Code on claude.ai/code, GitHub Actions, any Ubuntu machine):

```bash
./setup.sh                         # once: ffmpeg, sox, espeak-ng, Noto fonts, Mesa (GL), Python libs
./make.sh episodes/ep002.json      # voice -> sound -> picture -> check
./make.sh episodes/ep002.json espeak   # offline voice if the neural voice can't be reached
```

Output in `out/<id>/`: `zulmet-<id>.mp4`, `cover.jpg`, `sheet.jpg` (8 frames), `report.json`.
Render time ≈ 6 min on 4 CPU cores (software GL, no GPU needed).

The neural voice needs internet access to Microsoft's speech service (`edge-tts`, free, no key). In a
sandbox that blocks it, voice.py falls back to espeak and `report.json` says so. For the official
route set `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` (Azure Speech free tier) and use engine `azure`.
On GitHub, `.github/workflows/render.yml` renders an episode on push or by hand and uploads the MP4.

## 4. Checking before you hand it over

- `report.json` → `ok: true`, `voice_engine` = `edge` or `azure` (say so if it is `espeak`).
- Look at `sheet.jpg` and `cover.jpg`: eyes visible, captions readable, nothing cut by the
  TikTok side buttons (captions stay within the middle 76 %).
- Listen for wrong stress or mispronounced words; rewrite the line rather than changing the voice.

## 5. Posting copy (suggested)

Caption: one line of the secret as a question + "Növbəti sirr üçün izlə." Hashtags (3–5):
#zülmət #sirr #həyatdərsləri #azərbaycan #fyp. Posting is done by the owner; never post or schedule
from an automated run without the owner's yes.

## Files

- `style/style.json` — every fixed setting (size, voice, palette, captions, music). Owner decisions.
- `scripts/scene.frag` — the whole picture (GLSL). `scripts/still.py` — one frame for look checks.
- `scripts/voice.py`, `scripts/sound.py`, `scripts/render.py`, `scripts/check.py` — the pipeline.
- `episodes/` — one JSON per video. `out/` — renders (not kept in git).

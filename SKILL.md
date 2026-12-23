---
name: zulmet-video
description: Use when making, writing or checking a "Zülmət" short video — the Azerbaijani page where a dark ink-shadow entity with glowing ember eyes tells people one "secret of life" per video (TikTok, Reels, Shorts, 9:16). Covers the fixed look and sound rules, how to write an episode in Azerbaijani, how to make the scene pictures, and how to render with this repo so every video keeps the same format.
---

# Zülmət — format bible v2 ("Mürəkkəb kölgə" / ink shadow)

Zülmət is a page of its own. It has nothing to do with Gadimel or any other brand: no Gadimel name,
logo, link, repo or account in any video, caption or file. Everything here runs with free tools
(Python, ffmpeg, sox, GitHub Actions on this public repo). Nothing depends on Claude Duet.

The v1 look (hooded figure before an eclipse, `scripts/render.py`, `scene.frag`) is retired. Keep it only
as history; do not use it.

## 1. The look (fixed)

- **Style:** black-and-white ink drawing with crosshatching on old creased paper, in the spirit of
  graphic-novel horror reels. Clean and polished, not sketchy, not photoreal. Colours stay **pale**
  (cold, washed blue-grey tint per scene). The only strong colour is **ember orange** (eyes, emphasised words).
- **The entity:** a tall thin creature made of black ink strokes, round head, two big round eyes,
  long arms with long clawed fingers, standing in a narrow wooden corridor under one hanging bulb
  (`rigs/k1/char.png`, rig `rigs/k1-ink-shadow.json`, clean background `rigs/k1/plate-7.png`).
  It is cut into parts (head, torso, arms, legs); every part moves on its own (head sway and twitch,
  arm raise, breathing torso, slight leg sway). Fingers are part of the arm cut-outs, so nothing stays
  frozen on the background.
- **Frame:** torn paper edge, paper folds and stains overlay, **light vignette**, floating dust, slight
  camera jitter.
- **Broken-TV look (every video):** fine TV static over the picture, scan lines, a slow rolling light bar,
  red/blue colour fringes, now and then a torn line; on every cut and on the snap a short burst of
  torn lines, a vertical jump and stronger static. Captions are drawn on top, after the effect, so they
  stay clean and readable.
- **Captions:** word by word, font Caveat Brush (`assets/fonts`, full Azerbaijani letters), white with
  a soft shadow, emphasised words in ember orange. Entity shot: lower third (y 0.70). Scenes: top (y 0.10–0.12)
  so faces stay clear.

## 2. Structure of every video (fixed)

1. **First instant (0–0.55 s):** the whole entity is visible, full body, eyes dark.
2. **Dread rumble at ~1.0 s:** a short sucking swell, then a frightening, tense thunder-like rumble with
   a dark distorted brass hit and a sub drop (`sfx_dark.dread_rumble`). On the hit frame the eyes ignite
   and the camera **snaps** (0.14 s ease, short shake) to the face and upper body. This happens in every
   video. (The cane strike was dropped: Elcan did not like it.)
3. **Entity speaks the hook** (one line) while it moves: head twitch, arm raise, breathing.
4. **The idea is shown over several different moving pictures** (one picture per sentence, usually 8–10),
   never one picture for the whole idea. **Every picture must have something in it that clearly moves,
   so that it is easy to see on a phone** — dust and camera moves alone do not count. Examples:
   a lying man's eyes squeeze shut and open again (`eyelids`), a clock's hands really move with the ticking
   (`clock`, the drawn hands are erased first), blood flows through the vessels of an anatomical drawing
   (`blood`), a man turns his head and breathes, an arm jabs, breath leaves the nose, curtains move, a shadow
   creeps up a wall. Motions stay realistic and serious, never cartoonish.
   **Only the moving part moves.** Each moving part (hand and forearm, head, chest, curtain) is cut out on
   its own layer with a tight outline (`cut: "region"` with a hand-traced polygon, pivot on the joint), the
   background behind it is filled once, and only that layer turns or breathes (`scripts/layers.py`). The
   picture around a hand or head must never bend or wave. Eyes close with drawn lids inside the eye opening
   only (`eyelids` with the upper and lower lid lines). A closed lid is mid-grey skin in shadow with a dark lash
   line, never paper-white (a pale lid reads as a white eye with no pupil); check every blink on zoomed stills. Check: with camera and TV effect in mind, the
   background next to a moving part must look exactly the same in every frame; look at enlarged frames of
   the edges. Before sending, compare two frames
   from the start and the end of every scene: if the people look the same, the motion is too small.
5. **Camera in scenes:** choose per shot: slow push-in, slow pull-out, slow pan, or still. Not every shot
   needs a move.
6. **Ending:** no sudden cut. The last picture slowly blurs and darkens over about 1.5 s (`blur_len`),
   then the two red eyes slowly come up on the black screen, with a second, shorter rumble, and the video ends.
7. **Length:** more than 30 s, usually 35–45 s. The idea is explained fully, and where it fits, with a
   real scientific finding (see 5).

## 3. Sound (fixed)

- Dark sinking drone (dissonant cluster, glass, low rumble, air) at −11 dB, reversed whispers at −19 dB.
- Dread rumble at the snap and a shorter one at the end. A riser into each scene and a low sub hit on
  each cut. TV hiss under everything (−27 dB) and a short static burst on every cut.
- Scene sounds that match the picture: heartbeat, breath, scrape. **No creak / squeak sounds.**
- Voice on top (see 4). Master −14 LUFS.

## 4. Voice

The entity speaks with **Elcan's own recorded voice**, run through a timbre chain so the tone is
not human but the manner of speaking stays human (pauses, stress, breath). He records each episode's
lines on his phone; the file goes in `voice/epNNN.(m4a|wav|mp3)`. Do not replace it with a TTS voice
unless he asks.

**The voice is "D" (chosen by Elcan for Sirr 1, Dec 2026; he tried tones closer to other creators' reels and kept D).**
How it is made, three scripts, in this order:
1. `scripts/edit_voice.py raw.wav lines.json edited.wav timing.json --denoise 0.06` cuts the good take of every line
   out of his recording. `lines.json` gives each line's rough start/end in the raw file; anything outside (a first wrong
   take, a word said aside, breaths) is dropped. Find retakes before writing it: a speech piece whose sound matches the
   start of a later piece is the first take (MFCC + DTW, as in Sirr 1 v10), keep the later, corrected one.
   It denoises lightly (more, about 0.2, only for a noisy room), keeps every quiet word ending, caps pauses inside a line
   at 0.42 s, puts 0.9 s between lines (more before the closing lines, `gap_before`), line 1 at 1.42 s (after the snap).
   Then it speeds the speech up to **1.15x** (`--speed`, the default speed for this voice, Elcan Dec 23): `sox tempo -s`,
   so pitch and the D tone stay and the pauses shrink with it; line 1 stays at 1.42 s.
2. `scripts/voice_chain.py edited.wav voice.wav [--lowfix -11]` makes voice D: his voice 3.2 semitones down plus a
   second, lower voice (3.9 semitones down) 22 ms behind it, a quiet sub-octave layer, a light rasp in the voice itself
   (irregular 25–70 Hz flutter and a thin gritty top layer that only sounds while he speaks), presence +6 dB at 3 kHz,
   compression, light overdrive, short dark room reverb. `--lowfix` evens out a boomy close-mic take (−11 for the
   Dec 23 take). Elcan asked twice for clearer words: keep the presence boost, never add an airy/hiss layer.
3. `scripts/align_words.py episode.json edited.wav timing.json words.json` times every caption word from the speech
   itself (espeak-ng speaks each word, MFCC + DTW matches it to his voice, onsets and vowel peaks check it; numbers are
   spoken as words through the episode's `"say"` map, captions keep the digits). Then
   `scripts/fit_voice.py episode.json timing.json words.json` fits scenes and captions: each word appears when it is
   spoken (Elcan: captions must match the speech exactly). Report the words marked least sure.
Whispers, TV hiss, breath and riser sounds go silent while he speaks (they sound like wind under the words); the rest
of the atmosphere ducks by 84 % under the voice so every word is clear. Scenes start 0.35 s before their line, and a
line over 7 s gets a second, closer shot of the same picture. Keep the voice files out of the public repo.

## 5. Making an episode

1. **Write the lines** in Azerbaijani: one hook line for the entity, then 8–10 short sentences, each one a
   picture: the uncomfortable truth, then the explanation, then a sharp closing line. Calm, certain.
   No self-harm, no real people, no health or money claims stated as fact.
   **Science:** where it fits, add one or two real findings. Open the study or the university's own page
   first, keep the claim no stronger than the source (who was studied, how many, what exactly was found),
   and list every source in the episode file under `"sources"`. Never invent a study, a number or a name.
2. **Make the pictures.** Write a config like `samples/scenes_sirr1.json` (prompt starts with
   "black and white ink illustration with crosshatching on old creased paper, …, realistic, graphic novel,
   serious, eerie"; 768x1344; seeds 5 and 23). Run the `images` workflow by hand on GitHub with that config
   and a new `out_branch`; fetch the branch, pick the best seed (no extra limbs, eyes as wanted), copy into `scenes/`.
2b. **Sharpen the pictures (every video):** run the `upscale` workflow on GitHub with the new picture paths
   (Real-ESRGAN, free, 2x → 1536x2688) and put the results in `scenes_hd/`. Scene files point to `scenes_hd/`;
   coordinates in the episode file stay written for the 768 px picture and the renderer scales them.
   The entity uses `image_hd` / `plate_hd` the same way.
3. **Write the episode file** like `episodes/sirr-001.json`: duration, `cane_at` 1.0 (the snap; the name is kept for compatibility), `end_at`, emphasised
   words, the entity's caption with word times, then one block per picture with time span, caption words,
   camera (`z0 z1 cx0 cx1 cy0 cy1`), tint, **movers** (`breathe`, `head_turn`, `gesture`, `sway`, `fingers`,
   `curtain`, each a polygon or ellipse on the picture plus a pivot), objects (`breath` puffs from a nose,
   `branch_shadows`, `clock_hand` ticking second hand, `steam`, `glow` flickering lamp, `sparks` along nerves,
   `wall_shadow` the entity's own shadow creeping up a wall, `eyelids` with eye ellipses and blink times,
   `clock` working hour/minute/second hands, `blood` red pulses travelling along dark vessel lines in a box) and sounds (`breath`, `heartbeat`, `scrape`, `ticks`, `whispers`). Find coordinates by drawing a 50 px grid on the picture.
4. **Render:** `python3 scripts/ink_render.py episodes/sirr-001.json out/video.mp4` (needs
   `opencv-python-headless numpy pillow soundfile`, ffmpeg). About 40 s of CPU per second of video.
   The renderer always writes 1080x1920 H.264 High, **yuv420p**, faststart, high bitrate (crf 19, up to
   9 Mbit/s, which is Reels quality and still opens on Android), AAC, and then runs `scripts/check.py`, which fails
   on any other pixel format (yuv444p / High 4:4:4 will not play on Android phones), wrong size or loudness.
   Any later ffmpeg step (colour fix, trim, re-encode) must also keep `-pix_fmt yuv420p`; run
   `python3 scripts/check.py out/video.mp4` again on the final file before sending.
5. **Check before sending:** take full-size frames across the whole video and look for white slivers in or
   around the entity, a light gap between the feet and the floor shadow, frozen finger pieces, smeared patches on the corridor, swirls where a mover bends lines,
   captions covering faces. Fix and render again.

## 6. Files

- `scripts/ink_render.py` renderer · `scripts/ink.py` paper, torn edge, captions, framing ·
  `scripts/rig.py` cut-out rig · `scripts/warp.py` scene movers · `scripts/sfx_dark.py` all sounds.
- `scripts/gen_images.py` + `.github/workflows/images.yml` free SDXL-Lightning pictures on GitHub.
- `.github/workflows/inpaint.yml` redraws a background behind a cut-out (used for `rigs/k1/plate-*.png`).

---
name: zulmet-video
description: Use when making, writing or checking a "Zülmət" short video — the Azerbaijani page where a dark ink-shadow entity with glowing ember eyes tells people one "secret of life" per video (TikTok, Reels, Shorts, 9:16). Covers the fixed look and sound rules, how to write an episode in Azerbaijani, how to make the scene pictures, and how to render with this repo so every video keeps the same format.
---

# Zülmət — format bible v2 ("Mürəkkəb kölgə" / ink shadow)

**The page:** profile name "Qaranlıqdan gələn səs", handle `qaramurekkeb.az` (Qara Mürəkkəb), Elcan Dec 23 2026.
"Zülmət" is only the working name of this repo, skill and files; viewers never see it. Captions use `#qaramürəkkəb`,
never `#zülmət`. **No "sirr" for viewers** (Elcan: "sirr sözünü yığışdıraq"): not on covers, not in captions or
hashtags (`#sirr` is out), and no episode number on covers either. Files and ids stay `sirr-NNN` inside.

Zülmət is a page of its own. It has nothing to do with Gadimel or any other brand: no Gadimel name,
logo, link, repo or account in any video, caption or file. Everything here runs with free tools
(Python, ffmpeg, sox, espeak-ng; GitHub Actions on the public repo only for making pictures). Nothing depends
on Claude Duet: any Claude session with a Linux machine (claude.ai with code, Claude Code) and this repo can
make a video. Talk to Elcan in **Azerbaijani**.

**Second episode: `episodes/sirr-002.json`** (Dec 24 2026, "Sənə heç kim baxmır"; sent to Elcan Dec 24; he picked its cover and asked for no change to the video): new pictures, the entity standing inside a scene, a light that goes out.
**Approved reference: Sirr 001, `episodes/sirr-001.json` (v12, Dec 23 2026, 46 s, voice D with the spread).** When in doubt, do what it does.
The v1 look (hooded figure, `legacy/`) is retired: do not use anything in `legacy/`.

## 0. Quick start (a fresh session)

```
git clone https://github.com/gadimel/zulmet-studio && cd zulmet-studio
./setup.sh                                   # ffmpeg, sox, espeak-ng, .venv with the Python packages
P=.venv/bin/python
$P scripts/make.py lines episodes/sirr-002.json voice-from-elcan.m4a   # -> voice/sirr-002-lines.json draft
#   fix the draft by hand (see 4), then:
$P scripts/make.py voice episodes/sirr-002.json                         # voice D, captions, scene times
nohup $P scripts/make.py video episodes/sirr-002.json > out/sirr-002.log 2>&1 &   # 30-40 min, background
$P scripts/make.py status episodes/sirr-002.json                        # until it prints "finished"
$P scripts/make.py post episodes/sirr-002.json                          # Reels covers + caption (last step)
```
Result: `out/<ep>/zulmet-<ep>.mp4` (1080x1920) and `zulmet-<ep>-telefon.mp4` (720 p). `voice/` and `out/` are
git-ignored: **Elcan's voice never goes into the repo, GitHub Actions or any online service.** Render on the
session's own machine. A tool call times out long before a render ends, so always start `video` with nohup and
check `status`; if the machine stopped, run `video` again: finished ranges are kept.
For a quick look at one stretch: `$P scripts/make.py video episodes/<ep>.json --range 36-40`.

**Rebuilding an episode that is done:** the pictures, episode file and (from Sirr 002 on) the cut list `episodes/<ep>-lines.json` are in the repo;
only Elcan's recording is not, so ask him for it. Run `lines` with the recording, copy `episodes/<ep>-lines.json` over
`voice/<ep>-lines.json`, then `voice`, `video`, `post`. After a new episode, copy its final `voice/<ep>-lines.json` to `episodes/` (times only, no sound).

## 0b. Work order with Elcan (what worked for Sirr 1)

1. **Lines first.** Write the hook and 8–10 sentences (see 5.1), with real, opened sources for any science.
   Send him the text in Azerbaijani and wait until he approves it. Change words only with him.
2. **Ask for the recording:** he reads the approved lines on his phone in a quiet room, leaves 1–2 s between
   sentences, and if he says a sentence wrong he simply says it again (the first take is cut). He attaches the
   m4a straight in the chat. A take with a constant hum or hiss in the room needs more denoise and sounds worse.
3. **New pictures or new kinds of motion:** show him the pictures (or a short motion test, `episodes/_motion-test.json`
   with `make.py video --range`) before the full video. Pictures he has already approved need no new test.
4. **Full video**, then check it (section 5.5) before sending. Send the 1080 file and the phone copy.
5. **You cannot hear audio.** Say so plainly: you measured the voice, you did not listen. Name the caption words
   whose timing is least sure (`make.py voice` prints them) and say where you cut takes and changed pauses.
6. **Last step of every episode: Reels covers and caption** (`make.py post`). Elcan does not want a cover taken
   from the video. Draw covers on their own from the source art with `scripts/make_cover.py` (the `"post"."covers"`
   list in the episode, see the script's help). **Approved reference: Sirr 001's cover "gece"**
   (`episodes/sirr-001.json`): the episode's own scene (the man awake in bed) with the entity looming over it from
   the dark, eyes glowing. Second chosen cover: Sirr 002's "kuce" (`episodes/sirr-002.json`): the entity huge above the
   street, looking down on the people, with a question that contradicts the video's first line. **Every cover shows the entity together with the episode's scene, each time from a
   different angle or place** (Elcan, Dec 23). Covers without the entity are out, and so is the entity alone with no
   scene. Make 3–4 such covers per episode, each with its own title, and let him pick.
   **Other angles of the entity.** The approved art (`rigs/k1/char.png`) shows one front view. Keep it recognisable
   (round spiky ink head, two big round ember eyes, long thin clawed fingers) and vary it with what the script can
   do with that art: tilt it (`rotate`) so it leans in from a side or from above; crop it so only the head and eyes
   come round the edge of the frame or over a person's shoulder; let it peek from behind something in the scene
   (put the scene layer on top with `fade_x` / a crop so the object hides part of it); mirror it (`mirror`) to
   come from the other side; show it as a shadow on a wall or door with glowing eyes (`silhouette`, `multiply`);
   show only the eyes and the lit claws in the dark (`lights`) next to the scene's person; a small figure far
   down a corridor or in a doorway; a reflection in a window or mirror of the scene (lower `opacity`, `blur`).
   Never let the image model redraw it as part of a cover. A truly new view (side profile, from behind, crouching)
   needs new art: make it with the `images` workflow as its own picture, cut it like `rigs/k1`, and show it to
   Elcan for approval before using it on any cover or video.
   **No number and no word on covers** (Elcan Dec 23: first no "sirr", then no "001" either): only the picture and
   the title. The episode file name keeps its number inside (`sirr-002.json`). The video shows no number either.
   Title 3–5 words in Caveat Brush with one ember word.
   Sharpen the sources first: crop the part
   of `scenes_hd/` you need into `covers/src/` on a work branch, push it, run the `upscale` workflow on that branch
   (`gh api -X POST repos/gadimel/zulmet-studio/actions/workflows/upscale.yml/dispatches -f ref=<branch>
   -f 'inputs[files]=covers/src/a.png,covers/src/b.png' -f 'inputs[out_branch]=<out>' -f 'inputs[scale]=4'`; scale 4
   for close-ups, 2 for the rest; about 25 min), then `git show origin/<out>:covers_src_a.png > covers/up/a.png`.
   Keep the sharpened pictures a chosen cover uses in the repo as JPEG (quality 94, `covers/up/*.jpg`, so a fresh
   clone can rebuild it); PNGs and `covers/src/` stay git-ignored. All of Sirr 001's sharpened sources are on the branches `cover-up4`
   (char-head, HD crop 330,150-1130,1050) and `cover-up2` (char-body 280,120-1200,2360; face 0,300-1536,2688;
   argue full). Rules: no TV static or scan lines (clean ink on creased paper, ember glow), title and subject inside
   the centre 3:4 crop (y 240–1680; the script warns), composed at 2x and saved 1080x1920. Look at each cover full
   size and as a small thumbnail; check hands, eyes, edges and the Azerbaijani letters. Send the sheet
   `qapaq-hamisi.jpg` too.
   Caption (`make_post.py`, the episode's `"post"` block): the hook in one or two sentences, one easy question for
   the comments, one line asking to send it on, the sources by author, journal and year, about 5 hashtags with `#qaramürəkkəb` first, no
   Gadimel, no `#zülmət` and no "sirr" or `#sirr`. Both are proposals: he posts himself (Instagram: choose the cover image under "Edit cover").
7. He gives short notes ("1.15x", "sözlər aydın deyil"). Apply exactly those, change nothing else, and keep every
   earlier version file (new name for each version).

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
7. **Length:** more than 30 s, usually 40–50 s at 1.15x speech (Sirr 1: 46 s). The idea is explained fully, and where it fits, with a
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
lines on his phone (m4a in the chat); `make.py lines` puts it in `voice/<ep>-raw.wav`. Do not replace it with a
TTS voice unless he asks.

**The voice is "D" (chosen by Elcan for Sirr 1, Dec 2026; he tried tones closer to other creators' reels and kept D).**
`make.py lines` and `make.py voice` run these scripts; what they do:
0. **lines.json** (`make.py lines` writes a draft): `[{"line": 1, "src": [a, b]}, ...]`, the rough start/end of each
   line's good take in the raw recording. Line 1 is the entity's hook, then one line per sentence in order (a scene
   split into two shots is one line). The draft drops pieces that sound like the start of a later piece (first takes)
   and splits the rest at the longest gaps, but check it: each line's length must fit its syllables (about 5–6 per
   second for Elcan), and a word said aside (a short piece that matches no line) must fall outside every range.
   Use `"gap_before": 1.15` on the closing line for a longer pause before it.
1. `scripts/edit_voice.py raw.wav lines.json edited.wav timing.json --denoise 0.06` cuts the good take of every line
   out of his recording. `lines.json` gives each line's rough start/end in the raw file; anything outside (a first wrong
   take, a word said aside, breaths) is dropped. Find retakes before writing it: a speech piece whose sound matches the
   start of a later piece is the first take (MFCC + DTW, as in Sirr 1 v10), keep the later, corrected one.
   It denoises lightly (more, about 0.2, only for a noisy room), keeps every quiet word ending, caps pauses inside a line
   at 0.42 s, puts 0.9 s between lines (more before the closing lines, `gap_before`), line 1 at 1.42 s (after the snap).
   Then it speeds the speech up to **1.15x** (`--speed`, the default speed for this voice, Elcan Dec 23): `sox tempo -s`,
   so pitch and the D tone stay and the pauses shrink with it; line 1 stays at 1.42 s.
2. `scripts/voice_chain.py edited.wav voice.wav [--lowfix auto]` makes voice D: his voice 3.2 semitones down plus a
   second, lower voice (3.9 semitones down) 22 ms behind it, a quiet sub-octave layer, a light rasp in the voice itself
   (irregular 25–70 Hz flutter and a thin gritty top layer that only sounds while he speaks), presence +6 dB at 3 kHz,
   compression, light overdrive, short dark room reverb, and **the spread** (`--spread 8`, on by default, Elcan
   Dec 23: "Belə qalsın"): the voice itself spreads into a wide dark space that rises and falls with the words,
   8 dB under the voice, stereo, with no separate echoes and nothing ringing at a fixed pitch. Tuned strings
   (sympathetic resonance) were tried and rejected: never add them. `--lowfix` evens out a boomy close-mic take. Leave it on
   `auto`: it measures how much louder 60–150 Hz is than 400–1000 Hz in the speech (L) and sets
   lowfix = −1.8 × (L − 2.7), between −14 and 0 (Dec 22 take: L 2.7 → 0; Dec 23 take: L 8.9 → −11). Elcan asked twice for clearer words: keep the presence boost, never add an airy/hiss layer.
3. `scripts/align_words.py episode.json edited.wav timing.json words.json` times every caption word from the speech
   itself (espeak-ng speaks each word, MFCC + DTW matches it to his voice, onsets and vowel peaks check it; numbers are
   spoken as words through the episode's `"say"` map, captions keep the digits). Then
   `scripts/fit_voice.py episode.json timing.json words.json` fits scenes and captions: each word appears when it is
   spoken (Elcan: captions must match the speech exactly). Report the words marked least sure.
Whispers, TV hiss, breath and riser sounds go silent while he speaks (they sound like wind under the words); the rest
of the atmosphere ducks by 84 % under the voice so every word is clear. Scenes start 0.35 s before their line, and a
line over 7 s gets a second, closer shot of the same picture. Keep the voice files out of the public repo.

**A recording is checked by eye, not by ear.** `scripts/spectrogram.py voice/<ep>-raw.wav out/x.png 44-48 48-51` draws it. Compare the
pieces with the text: a line may be read twice (the first take goes), a phone may buzz (perfectly level lines for 0.3 s or more: cut it), a pause may fall inside a sentence.
When the automatic match puts a caption word wrong, read its start off the picture and put it into the line's `"marks"` in
`voice/<ep>-lines.json` (`{"line": 8, "src": [45.72, 50.55], "marks": {"bəlkə": 48.13}}`, raw seconds).

## 5. Making an episode

1. **Write the lines** in Azerbaijani: one hook line for the entity, then 8–10 short sentences, each one a
   picture: the uncomfortable truth, then the explanation, then a sharp closing line. Calm, certain.
   No self-harm, no real people, no health or money claims stated as fact.
   **Science:** where it fits, add one or two real findings. Open the study or the university's own page
   first, keep the claim no stronger than the source (who was studied, how many, what exactly was found),
   and list every source in the episode file under `"sources"`. Never invent a study, a number or a name.
   Numbers are written in digits in the captions and spoken as words: add them to the episode's `"say"` map
   (`"2010-cu": "iki min onuncu"`).
2. **Make the pictures** (only for new scenes; the Sirr 1 pictures in `scenes_hd/` can be reused). Write a config
   like `samples/scenes_sirr1.json` (prompt starts with "black and white ink illustration with crosshatching on
   old creased paper, …, realistic, graphic novel, serious, eerie"; 768x1344; seeds 5 and 23). Run the `images`
   workflow by hand on GitHub with that config and a new `out_branch`; fetch the branch, pick the best seed
   (no extra limbs, eyes as wanted), copy into `scenes/`. Pictures hold no voice, so GitHub is fine for them.
2b. **Sharpen the pictures:** run the `upscale` workflow with the new picture paths (Real-ESRGAN, 2x →
   1536x2688) and put the results in `scenes_hd/`. Coordinates in the episode file stay written for the 768 px
   picture; the renderer scales them. The entity uses `image_hd` / `plate_hd` the same way.
3. **Write the episode file**: copy `episodes/sirr-001.json` to `episodes/sirr-NNN.json` and change the captions
   (the text: one scene per sentence; `make.py voice` sets all times), `emphasis` words, `say`, `sources`, and per
   scene the picture, camera (`z0 z1 cx0 cx1 cy0 cy1`), tint, **movers** (`breathe`, `head_turn`, `gesture`, `sway`,
   `fingers`, `curtain`, each a polygon on the picture plus a pivot), objects (`breath` puffs from a nose,
   `branch_shadows`, `steam`, `glow` flickering lamp, `sparks` along nerves, `wall_shadow` the entity's own shadow
   creeping up a wall, `eyelids` with upper and lower lid lines, `clock` working hands, `blood` pulses along vessel
   lines in a box) and sounds (`breath`, `heartbeat`, `scrape`, `ticks`, `whispers`). `cane_at` 1.0 is the snap.
   Newer pieces (sirr-002): mover `tremble` (a nervous shake: a chin, a microphone); objects `entity` (the approved entity stands
   in a picture drawn without it: `foot` [x, y], `scale`, eyes light up `at`), `ember_eyes` (`spots` [[x, y, r]]) and `lamp_off` (a lamp
   goes out and the room stays almost black). `"at_word": n` (object) and `"beat_word": n` (gesture) tie the moment to the n-th word
   (counted from 0) of that line, so it happens as the word is spoken. `"tail"` in the episode: seconds the last picture stays after the last word
   (2.0 when the last picture needs time, default 0.9).
   Find coordinates by drawing a 50 px grid on the picture. Long lines get a second, closer shot from
   `second_shot_camera`.
4. **Voice and render:** section 0. The renderer writes 1080x1920 H.264 High, **yuv420p**, crf 19 (up to 9 Mbit/s,
   Reels quality that still opens on Android), AAC, −14 LUFS; `scripts/check.py` fails on anything else
   (yuv444p will not play on Android phones). Any later ffmpeg step must keep `-pix_fmt yuv420p`; run
   `check.py` again on whatever file you send.
4b. **Look before the long render.** `scripts/preview_scenes.py episodes/<ep>.json out/preview` makes the picture sheet Elcan approves
   (still pictures with their lines). `STILLS="5.3,8.3,20.5" .venv/bin/python scripts/ink_render.py episodes/<ep>.json out/st/s.mp4`
   writes single finished frames in about a minute: check edges, blinks and captions there first.
5. **Check before sending** (on frames, `ffmpeg -ss <t> -i video.mp4 -frames:v 1 x.jpg`, zoomed where it matters):
   - every blink: the closed lid is mid-grey with a lash line, never white; nothing outside the eye changes;
   - every moving hand, head or curtain: the background next to it is identical in two frames;
   - frames at the start and end of every scene: the motion is big enough to see on a phone;
   - captions: at the start time of a few words (from `voice/<ep>-words.json`) that word is the newest one shown;
     the least sure words especially. Captions never cover a face;
   - the entity: no white slivers, no gap between feet and floor shadow, no smeared corridor;
   - the end: slow blur, then the two red eyes; the file passes `check.py`.

## 6. Files

- `scripts/make.py` the whole pipeline (lines, voice, video, status, post) · `scripts/make_cover.py` Reels covers from source art ·
  `scripts/make_avatar.py` profile picture (`make_avatar.py out.png 0.9`, square, centred for the round crop) from the approved head ·
  `scripts/make_post.py` Reels caption.
- `scripts/edit_voice.py` cut and pace the recording · `scripts/voice_chain.py` voice D ·
  `scripts/align_words.py` caption word times · `scripts/align_words_lib.py` retake finder · `scripts/fit_voice.py`
  scenes and captions to the voice.
- `scripts/ink_render.py` renderer · `scripts/ink.py` paper, torn edge, captions · `scripts/rig.py` cut-out rig ·
  `scripts/layers.py` cut-out movers · `scripts/warp.py` older movers · `scripts/sfx_dark.py` all sounds ·
  `scripts/check.py` hard checks.
- `scripts/preview_scenes.py` picture sheet for approval · `scripts/place_entity.py` puts the approved entity in a still · `scripts/spectrogram.py` the recording as a picture.
- `scripts/gen_images.py` + `.github/workflows/images.yml` free SDXL-Lightning pictures on GitHub;
  `.github/workflows/upscale.yml` sharpening; `.github/workflows/inpaint.yml` redraws a background behind a cut-out.
- `episodes/sirr-001.json` approved reference; `episodes/old/` earlier versions; `legacy/` retired v1 look.

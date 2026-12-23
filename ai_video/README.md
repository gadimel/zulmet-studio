# AI video: Zülmət pictures to moving clips (Kaggle, free GPU)

Turns a scene picture (for example `scenes/bed.png`) into a short moving clip with **Wan 2.2 TI2V-5B**
(Apache-2.0, commercial use allowed, not gated) on Kaggle's free **GPU T4 x2**. The first frame is the
picture itself; the model animates from there. Clips are silent: voice, captions, the TV look and sound
come from the Zülmət renderer as before. This folder does not touch the render scripts.

## Run

**Actions → ai-video → Run workflow**: pick a jobs file (default `ai_video/jobs/sirr1-test.json`) and a
results branch (default `ai-video-output`, never `main`). The workflow builds a private Kaggle notebook
(`build_notebook.py` + `notebook_code.py`), starts it and waits (`kaggle_run.py`), then puts the MP4s,
`manifest.json` and the Kaggle log in `ai-video-out/<jobs file name>/` on that branch.

## Jobs file

```json
{"jobs": [
  {"name": "bed-eyes", "image": "scenes/bed.png", "prompt": "Black and white ink engraving ...",
   "seed": 5, "width": 512, "height": 896, "frames": 81, "steps": 30, "guidance": 5.0, "fps": 24}
]}
```

- `image`: a picture path in this repo. The notebook downloads it from the exact commit the workflow
  runs on, so commit the picture first. It is centre-cropped to the clip's shape, never stretched.
  Leave `image` out for a text-only clip.
- Size must be a multiple of 32 (512x896 is the pictures' 9:16 shape); frames are 4k+1 (81 ≈ 3.4 s).
- **Elcan's motion rule: only the moving part moves.** Write it into every prompt: "Locked-off static
  camera", name the one thing that moves and how, say that everything else "stays completely still",
  and "same drawing style and lines in every frame". The default negative prompt already lists camera
  moves, morphing background and style change.
- `manifest.json` gives each clip `first_frame_diff` (how far frame 1 drifted from the picture) and
  `first_last_diff` (how much changed overall). A big `first_last_diff` on a scene that should barely
  move means the background moved: check the clip before using it.
- At most 12 clips per file; expect a few minutes per clip (the first run also downloads about 30 GB).
  Kaggle gives about 30 free GPU hours a week.

## Untested

The GPU part has not run yet (it needs the Kaggle secrets). Things to watch on the first run: whether
fp16 on the T4 gives clean frames (the notebook retries a NaN/black clip in bf16), the time per clip, and
how well Wan keeps the engraving still around the moving part.

---

## Elcan üçün

Gadi Studio üçün etdiyin Kaggle addımları burada da lazımdır, yalnız secret-lər bu reponun öz
ayarlarına da əlavə olunmalıdır:

1. https://www.kaggle.com hesabı, telefon təsdiqi və **API → Generate New Token** (Gadi Studio-dakı
   addımlarla eyni; artıq edibsənsə, eyni tokeni işlət).
2. https://github.com/gadimel/zulmet-studio/settings/secrets/actions → **New repository secret**:
   - `KAGGLE_USERNAME`: Kaggle istifadəçi adın
   - `KAGGLE_API_TOKEN`: Kaggle tokenin
3. Claude-a "Kaggle hazırdır" yaz, sınaq kliplərini işə salıb göstərəcək.

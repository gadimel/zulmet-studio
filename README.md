# Zülmət studio

Short vertical videos (1080x1920) for the Zülmət page: a dark entity that tells one secret of life
per video in Azerbaijani. Everything is made by code here: picture (GLSL shader), voice chain, music
and stings, captions. No paid service, no account needed.

- Format bible and how to write an episode: `SKILL.md`
- Setup once: `./setup.sh` · Render: `./make.sh episodes/ep001.json`
- GitHub: `.github/workflows/render.yml` renders on push or by hand and uploads the video.

Style samples (images + voice) for choosing a look: run the `samples` workflow by hand; results land on
branch `samples-output`.

All rights reserved. The code and characters here are not licensed for reuse.

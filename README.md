# Zülmət studio

Short vertical videos for the Azerbaijani page **Qara Mürəkkəb** (@qaramurekkeb.az; "Zülmət" is the working name here): an ink-shadow entity tells one secret of life per video.
Everything is free and runs on any Linux machine; nothing depends on Claude Duet.

- **How to make a video:** read `SKILL.md` (format, work order with Elcan, every command).
- **Setup:** `./setup.sh`, then `.venv/bin/python scripts/make.py ...` (see SKILL.md section 0).
- **Reference:** `episodes/sirr-001.json` (Sirr 001 v12, approved Dec 23 2026).
- Voice recordings (`voice/`) and renders (`out/`) are git-ignored and never leave the machine that renders.
- GitHub Actions here only make pictures (`images`, `upscale`, `inpaint`), by hand. Nothing renders on push.
- `legacy/` is the retired v1 look; do not use it.

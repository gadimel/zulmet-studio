#!/usr/bin/env bash
# One-time setup on Ubuntu/Debian (a Claude Code / claude.ai cloud machine, or any Linux machine).
# Renders run on this machine, never on GitHub: Elcan's voice must not go to the public repo or Actions.
set -e
cd "$(dirname "$0")"
SUDO=""; [ "$(id -u)" != "0" ] && SUDO="sudo"
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq --no-install-recommends ffmpeg sox libsox-fmt-all espeak-ng >/dev/null
if [ ! -d .venv ]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
mkdir -p voice out
.venv/bin/python - <<'P'
import cv2, numpy, scipy, soundfile, PIL; print("python packages ok, opencv", cv2.__version__)
P
for t in ffmpeg sox espeak-ng; do command -v $t >/dev/null || { echo "missing $t"; exit 1; }; done
espeak-ng --voices=az | grep -q az || { echo "espeak-ng has no Azerbaijani voice"; exit 1; }
echo "setup ok: use .venv/bin/python scripts/make.py ..."

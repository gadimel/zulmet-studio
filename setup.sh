#!/usr/bin/env bash
# One-time setup on Ubuntu/Debian (Claude Code cloud, GitHub Actions, any Linux machine).
set -e
SUDO=""; [ "$(id -u)" != "0" ] && SUDO="sudo"
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq --no-install-recommends ffmpeg sox espeak-ng fonts-noto-core fonts-noto-extra \
  libegl1 libgl1 libegl-mesa0 libgl1-mesa-dri >/dev/null
python3 -m pip install -q -r "$(dirname "$0")/requirements.txt" 2>/dev/null || \
python3 -m pip install -q --break-system-packages -r "$(dirname "$0")/requirements.txt"
echo "setup ok"

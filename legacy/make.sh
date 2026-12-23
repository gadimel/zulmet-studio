#!/usr/bin/env bash
# Render one episode:  ./make.sh episodes/ep001.json  [engine: edge|azure|espeak]
# Output: out/<id>/zulmet-<id>.mp4 plus voice.wav, mix.wav, timing.json, cover.jpg
set -e
cd "$(dirname "$0")"
EP="$1"; ENGINE="${2:-}"
ID=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['id'])" "$EP")
WD="out/$ID"; mkdir -p "$WD"
python3 scripts/voice.py "$EP" "$WD" ${ENGINE:+--engine $ENGINE}
python3 scripts/sound.py "$WD"
python3 scripts/render.py "$EP" "$WD" "$WD/zulmet-$ID.mp4"
python3 scripts/check.py "$EP" "$WD" "$WD/zulmet-$ID.mp4"

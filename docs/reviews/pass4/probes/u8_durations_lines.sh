#!/bin/bash
# Probe (T7, 3g): check --durations on a demo copy with 7 of 8 files damaged (readable, not media) and the
# 8th with a wrong duration_s; then all 8 damaged. Exit code and every line printed. Host only, no Docker.
# Needs scripts/dev/make_demo.sh first. Run from the repo root: bash docs/reviews/pass4/probes/u8_durations_lines.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1; trap 'rm -rf "$T"' EXIT
cp -r "$ROOT/demo" "$T/station"; rm -rf "$T/station/state/"*
for n in 2 3 4 5 6 7 8; do head -c 50000 /dev/urandom > "$T/station/library/demo-episode-$n.mp4"; done
sed -i '0,/duration_s:.*/s//duration_s: 99/' "$T/station/catalog.yaml"
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check --durations > "$T/o" 2>&1
echo "7 damaged + 1 wrong length: exit $?"; sed "s#$T#<tmp>#g" "$T/o" | sed 's/^/    /'
head -c 50000 /dev/urandom > "$T/station/library/demo-episode-1.mp4"
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check --durations > "$T/o" 2>&1
echo "all 8 damaged: exit $?"; sed "s#$T#<tmp>#g" "$T/o" | sed 's/^/    /' | tail -3

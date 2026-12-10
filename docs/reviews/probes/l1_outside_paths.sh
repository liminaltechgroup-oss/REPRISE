#!/bin/bash
# Live probe: library_root as an absolute path outside the station folder (config.example.yaml and the
# scheduler both allow it). scripts/run.sh's host-side check passes, but the container only mounts the
# station folder, so every pick fails inside the engine and the standby clip airs for as long as it runs.
# Mounts exactly what scripts/run.sh mounts. Needs scripts/dev/make_demo.sh first. Container: playout-review.
# Run from the repo root: bash docs/reviews/probes/l1_outside_paths.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
[ -f "$ROOT/demo/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
T=$(mktemp -d); ST="$T/station"; mkdir -p "$ST/media" "$ST/state"
trap 'docker rm -f playout-review >/dev/null 2>&1; rm -rf "$T"' EXIT
cp "$ROOT/demo/catalog.yaml" "$ST/"; cp "$ROOT/demo/media/standby.mp4" "$ST/media/"
printf "cooldown_hours: 0.02\ntopic_gap: 1\npaths:\n  library_root: %s/demo/library\n" "$ROOT" > "$ST/config.yaml"
echo "host check (what run.sh runs before starting the engine):"
python3 "$ROOT/playout/scheduler.py" --config "$ST/config.yaml" check; echo "  exit $?"
docker rm -f playout-review >/dev/null 2>&1
timeout 40 docker run --rm --name playout-review --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$ROOT":/playout:ro -v "$ST":/station -e PLAYOUT_STATION=/station -e OVERLAY=0 \
  -e PLAYOUT_TEST_FILE=/station/out.flv playout > "$T/engine.log" 2>&1
echo "40 s engine run: scheduler failures $(grep -c 'scheduler failed' "$T/engine.log"), episodes picked $(grep -c 'scheduler: annotate' "$T/engine.log"), standby switches $(grep -c 'Switch to standby' "$T/engine.log")"
grep -m1 'scheduler failed' "$T/engine.log" | cut -c1-220

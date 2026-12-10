#!/bin/bash
# Probe (new mechanism g): how long 'check --durations' takes on a 300-file station, on the host and
# inside the engine image the way scripts/run.sh runs it at every start.
# The 300 files are hard links to the demo episodes under 300 names (ffprobe opens each one), so the
# time is per-file process and header cost, the same for a 1-hour file with its index at the front.
# Needs demo/ (scripts/dev/make_demo.sh) and the "playout" image. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/library" "$T/media" "$T/state"
cp "$ROOT/demo/media/standby.mp4" "$T/media/"
cp "$ROOT/demo/config.yaml" "$T/config.yaml"
: > "$T/catalog.yaml"
SOURCES=("$ROOT"/demo/library/*.mp4)
for n in $(seq -w 1 300); do
  src=${SOURCES[$((10#$n % ${#SOURCES[@]}))]}
  ln "$src" "$T/library/ep$n.mp4" 2>/dev/null || cp "$src" "$T/library/ep$n.mp4"
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")
  printf -- "- id: ep%s\n  file: ep%s.mp4\n  duration_s: %s\n" "$n" "$n" "$d" >> "$T/catalog.yaml"
done
s=$(date +%s.%N); python3 "$ROOT/playout/scheduler.py" --config "$T/config.yaml" check --durations > "$T/o" 2>&1; c=$?
echo "host: exit $c, $(echo "$(date +%s.%N) - $s" | bc) s : $(cut -c1-160 "$T/o")"
s=$(date +%s.%N)
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT":/playout:ro -v "$T":/station \
  --entrypoint python3 playout /playout/playout/scheduler.py --config /station/config.yaml check --durations > "$T/o" 2>&1; c=$?
echo "in the engine image (as run.sh does it): exit $c, $(echo "$(date +%s.%N) - $s" | bc) s : $(cut -c1-160 "$T/o")"

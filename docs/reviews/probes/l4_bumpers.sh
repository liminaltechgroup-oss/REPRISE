#!/bin/bash
# Live probe: the bumper path. make_demo.sh creates media/bumpers/ but puts nothing in it, so no proof
# script ever runs the rotate() branch of liquidsoap/playout.liq. This adds two 4 s bumper clips (made
# with prep standby, so they match the stream format) and runs the engine for 90 s to a file.
# Needs scripts/dev/make_demo.sh first. Container: playout-review. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
[ -f "$ROOT/demo/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
T=$(mktemp -d); ST="$T/station"
trap 'docker rm -f playout-review >/dev/null 2>&1; rm -rf "$T"' EXIT
cp -r "$ROOT/demo" "$ST"; rm -rf "$ST/state/"* "$ST/out/"* "$ST/masters"
for n in 1 2; do
  ffmpeg -v error -y -f lavfi -i "color=c=blue:size=1280x720:rate=30" -f lavfi -i "sine=frequency=$((900 + 100 * n))" -t 4 \
    -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$T/b$n.mp4"
  mkdir -p "$T/b$n/media"; cp "$ST/config.yaml" "$T/b$n/config.yaml"
  python3 "$ROOT/playout/prep.py" --config "$T/b$n/config.yaml" standby "$T/b$n.mp4" > /dev/null
  cp "$T/b$n/media/standby.mp4" "$ST/media/bumpers/bumper$n.mp4"
done
ls "$ST/media/bumpers"
docker rm -f playout-review >/dev/null 2>&1
timeout 90 docker run --rm --name playout-review --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$ROOT":/playout:ro -v "$ST":/station -e PLAYOUT_STATION=/station -e OVERLAY=1 \
  -e PLAYOUT_TEST_FILE=/station/out/test.flv playout > "$T/engine.log" 2>&1
eval "$(python3 "$ROOT/scripts/dev/station_facts.py" "$ST" "$T/engine.log")"
OUT="$ST/out/test.flv"
echo "picks $picks, aired $aired, waiting $waiting; bumper tracks started $(grep -c 'bumpers.*Prepared\|bumpers.*New track\|Switch to bumpers' "$T/engine.log")"
echo "engine errors $(grep -iE 'exception|Runtime_error|severe|critical' "$T/engine.log" | grep -vc liq-cache), aired report failures $aired_report_failures, standby switches $standby_switches"
echo "output: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" | cut -d. -f1) s, gaps over 100 ms $(ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT" | awk 'NR>1 && $1-p>0.1 {n++} {p=$1} END {print n+0}'), decode errors $(ffmpeg -v error -i "$OUT" -f null - 2>&1 | wc -l)"
grep -E "Switch to|scheduler: annotate" "$T/engine.log" | sed -E 's/annotate:title="[^"]*",//' | cut -c12-120 | head -14
python3 "$ROOT/playout/scheduler.py" --config "$ST/config.yaml" report --hours 1

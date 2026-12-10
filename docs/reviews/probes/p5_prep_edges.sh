#!/bin/bash
# Probe: does prep notice when the file it writes is wrong?
#   a. master whose sound stops before its picture (a common export fault)
#   b. --cut whose end is past the end of the master
#   c. --cut that removes everything after START (END far beyond), so most of the episode is lost
# For each, prep's exit code, the catalog duration, and the real per-stream durations of the output.
# Run from the repo root: bash docs/reviews/probes/p5_prep_edges.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/st"
printf "cooldown_hours: 1\npaths:\n  library_root: library\nformat:\n  width: 320\n  height: 240\n  fps: 10\n  video_kbps: 300\n" > "$T/st/config.yaml"
prep() { python3 "$ROOT/playout/prep.py" --config "$T/st/config.yaml" "$@"; }
streams() { ffprobe -v error -show_entries stream=codec_type,duration -of csv=p=0 "$1" | tr '\n' ' '; }

ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10:duration=12 -f lavfi -i sine=duration=4 -c:v libx264 -c:a aac "$T/shortaudio.mp4"
echo "a. master streams (type,seconds): $(streams "$T/shortaudio.mp4")"
prep add "$T/shortaudio.mp4" --id a > /dev/null 2>&1; echo "   prep exit $?; catalog: $(grep -A3 'id: a$' "$T/st/catalog.yaml" | grep duration_s | xargs)"
echo "   library file streams: $(streams "$T/st/library/a.mp4")"

ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10:duration=10 -f lavfi -i sine=duration=10 -c:v libx264 -c:a aac "$T/ten.mp4"
prep add "$T/ten.mp4" --id b --cut 4 60 > /dev/null 2>&1; echo "b. --cut 4 60 on a 10 s master: prep exit $?; catalog: $(grep -A3 'id: b$' "$T/st/catalog.yaml" | grep duration_s | xargs)"
echo "   library file streams: $(streams "$T/st/library/b.mp4" 2>/dev/null)"
prep add "$T/ten.mp4" --id c --cut 0 60 > "$T/c.out" 2>&1; echo "c. --cut 0 60 on a 10 s master (removes everything): prep exit $?; $(tail -c 200 "$T/c.out" | tr '\n' ' ')"
echo "   catalog: $(grep -A3 'id: c$' "$T/st/catalog.yaml" | grep duration_s | xargs)  library file: $(ls "$T/st/library/" | tr '\n' ' ')"

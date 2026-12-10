#!/bin/bash
# Probe (new mechanism f): can prep still pass a bad file? The new length check allows the prepared
# file to differ from the expected length by max(1 s, 1 percent): 36 s per hour of episode.
# A Matroska master whose last seconds are missing (a copy or export cut short) still declares its
# full length in its header, ffmpeg decodes what is there and exits 0, and the prepared file is
# short by that much. Here: a 600 s master with its last ~0.7 percent of bytes cut off.
# Small output format so the encode is quick. Needs ffmpeg. Temporary folder only. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/st/library"
printf "paths:\n  library_root: library\nformat:\n  width: 320\n  height: 180\n  video_kbps: 300\n" > "$T/st/config.yaml"
ffmpeg -v error -y -f lavfi -i testsrc2=size=320x180:rate=25:duration=600 -f lavfi -i sine=frequency=440:duration=600 \
  -c:v libx264 -preset ultrafast -g 25 -pix_fmt yuv420p -c:a aac "$T/full.mkv"
SIZE=$(stat -c %s "$T/full.mkv"); KEEP=$((SIZE * 993 / 1000))
head -c "$KEEP" "$T/full.mkv" > "$T/master.mkv"
echo "master header says: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$T/master.mkv") s"
echo "picture actually present: $(ffprobe -v error -select_streams v:0 -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$T/master.mkv") frames at 25 fps (600 s would be 15000)"
python3 "$ROOT/playout/prep.py" --config "$T/st/config.yaml" add "$T/master.mkv" --id cut-short > "$T/o" 2>&1
echo "prep exit $?: $(sed "s#$T#<tmp>#g" "$T/o" | tr '\n' ' ')"
echo "library file streams: $(ffprobe -v error -show_entries stream=codec_type,duration -of csv=p=0 "$T/st/library/cut-short.mp4" 2>&1 | tr '\n' ' ')"
grep duration_s "$T/st/catalog.yaml"

#!/bin/bash
# Probe (T8): a master whose picture starts 3 s after its sound (h1 case b), prepared with the
# --accept-length that prep's refusal recommends. Shows the streams of the prepared library file:
# the 3 s offset is kept (picture from 3 s, sound from 0).
# Run from the repo root: bash docs/reviews/pass3/probes/h2_late_picture_accept_length.sh   (about 10 s)
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/st/library"
printf "cooldown_hours: 24\npaths:\n  library_root: library\nformat:\n  width: 320\n  height: 180\n  fps: 30\n  keyframe_seconds: 2\n  video_kbps: 300\n  audio_kbps: 96\n  loudness_lufs: -16\n" > "$T/st/config.yaml"
ff() { ffmpeg -hide_banner -loglevel error -y "$@"; }
ff -f lavfi -i "testsrc2=size=320x180:rate=30" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 60 \
   -map 0:v -map 1:a -c:v libx264 -preset ultrafast -c:a aac "$T/tmp.mp4"
ff -itsoffset 3 -i "$T/tmp.mp4" -i "$T/tmp.mp4" -map 0:v -map 1:a -c copy "$T/late.mp4"
echo "master streams (type,start,length): $(ffprobe -v error -show_entries stream=codec_type,start_time,duration -of csv=p=0 "$T/late.mp4" | tr '\n' ' ')"
python3 "$ROOT/playout/prep.py" --config "$T/st/config.yaml" add "$T/late.mp4" > "$T/o" 2>&1
echo "prep without the flag: exit $? : $(tail -1 "$T/o" | cut -c1-140)"
python3 "$ROOT/playout/prep.py" --config "$T/st/config.yaml" add "$T/late.mp4" --accept-length > "$T/o" 2>&1
echo "prep --accept-length: exit $? : $(head -1 "$T/o" | cut -c1-140)"
echo "prepared file streams (type,start,length): $(ffprobe -v error -show_entries stream=codec_type,start_time,duration -of csv=p=0 "$T/st/library/late.mp4" | tr '\n' ' ')"

#!/bin/bash
# Probe (S6 fix): prep's new 2-second length rule against master shapes a real library can contain.
# A small output format (320x180) keeps the encodes quick; the length rule does not depend on size.
#  a) sound starts 3 s after the picture (sound track with a late first timestamp)
#  b) picture starts 3 s after the sound
#  c) 59.94 fps, 10 minutes
#  d) 29.97 fps, 2 hours
#  e) MPEG-TS master whose streams start at 1.4 s (as broadcast captures do)
#  f) sound 3 s longer than the picture
# For each: prep's exit code, its last message, and the lengths of the prepared file.
# Run from the repo root: bash docs/reviews/pass3/probes/h1_prep_master_shapes.sh   (about 5 minutes)
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/station/library" "$T/m"
cat > "$T/station/config.yaml" <<'EOF'
cooldown_hours: 24
paths:
  library_root: library
format:
  width: 320
  height: 180
  fps: 30
  keyframe_seconds: 2
  video_kbps: 300
  audio_kbps: 96
  loudness_lufs: -16
EOF
ff() { ffmpeg -hide_banner -loglevel error -y "$@"; }
V="testsrc2=size=320x180"
ff -f lavfi -i "$V:rate=30" -f lavfi -i "sine=frequency=440:sample_rate=48000" -filter_complex "[1:a]adelay=3000:all=1[a]" \
   -map 0:v -map "[a]" -t 60 -c:v libx264 -preset ultrafast -c:a aac "$T/m/a_sound_late.mp4"
ff -f lavfi -i "$V:rate=30" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 60 \
   -map 0:v -map 1:a -c:v libx264 -preset ultrafast -c:a aac "$T/m/b_tmp.mp4"
ff -itsoffset 3 -i "$T/m/b_tmp.mp4" -i "$T/m/b_tmp.mp4" -map 0:v -map 1:a -c copy "$T/m/b_picture_late.mp4"
ff -f lavfi -i "$V:rate=60000/1001" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 600 \
   -c:v libx264 -preset ultrafast -c:a aac "$T/m/c_5994.mp4"
ff -f lavfi -i "$V:rate=30000/1001" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 7200 \
   -c:v libx264 -preset ultrafast -c:a aac "$T/m/d_2h_2997.mp4"
ff -f lavfi -i "$V:rate=30000/1001" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 60 \
   -c:v libx264 -preset ultrafast -c:a aac -output_ts_offset 1.4 -f mpegts "$T/m/e_ts_offset.ts"
ff -f lavfi -i "$V:rate=30" -f lavfi -i "sine=frequency=440:sample_rate=48000" -map 0:v -map 1:a \
   -t:v 60 -t:a 63 -c:v libx264 -preset ultrafast -c:a aac "$T/m/f_sound_longer.mp4" 2>/dev/null || \
ff -f lavfi -i "$V:rate=30:duration=60" -f lavfi -i "sine=frequency=440:sample_rate=48000:duration=63" \
   -map 0:v -map 1:a -c:v libx264 -preset ultrafast -c:a aac "$T/m/f_sound_longer.mp4"
for m in a_sound_late.mp4 b_picture_late.mp4 c_5994.mp4 d_2h_2997.mp4 e_ts_offset.ts f_sound_longer.mp4; do
  src=$(ffprobe -v error -show_entries stream=codec_type,start_time,duration -of csv=p=0 "$T/m/$m" | tr '\n' ' ')
  python3 "$ROOT/playout/prep.py" --config "$T/station/config.yaml" add "$T/m/$m" > "$T/o" 2>&1; code=$?
  id=$(echo "${m%.*}" | tr '_' '-')
  out=$(ffprobe -v error -show_entries stream=codec_type,duration -of csv=p=0 "$T/station/library/$id.mp4" 2>/dev/null | tr '\n' ' ')
  echo "$m"
  echo "   master streams (type,start,length): $src"
  echo "   prep exit $code: $(tail -c 300 "$T/o" | tr '\n' ' ' | sed "s#$T#<tmp>#g")"
  echo "   prepared file: ${out:-none}"
done

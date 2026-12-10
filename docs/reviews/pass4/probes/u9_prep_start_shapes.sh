#!/bin/bash
# Probe (T8, 3i): prep's new start check (picture and sound must start within 0.5 s).
#  1) picture starts 3 s after the sound (the third reviewer's case b), with and without --accept-length
#  2) SOUND starts 3 s after the picture (a real late first timestamp, not inserted silence)
#  3) a small real offset: sound starts 0.3 s after the picture
#  4) the same 0.3 s offset, plus a cut
# For each: prep's exit and message, and the prepared file's stream starts and lengths.
# Small output format for speed. Temporary files under docs/reviews/pass4/scratch/.
# Run from the repo root: bash docs/reviews/pass4/probes/u9_prep_start_shapes.sh   (about 1 minute)
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/station/library" "$T/m"
cat > "$T/station/config.yaml" <<'EOC'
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
EOC
ff() { ffmpeg -hide_banner -loglevel error -y "$@"; }
ff -f lavfi -i "testsrc2=size=320x180:rate=30" -f lavfi -i "sine=frequency=440:sample_rate=48000" -t 60 \
   -map 0:v -map 1:a -c:v libx264 -preset ultrafast -c:a aac "$T/m/base.mp4"
ff -itsoffset 3 -i "$T/m/base.mp4" -i "$T/m/base.mp4" -map 0:v -map 1:a -c copy "$T/m/p1_picture_late.mp4"
ff -i "$T/m/base.mp4" -itsoffset 3 -i "$T/m/base.mp4" -map 0:v -map 1:a -c copy "$T/m/p2_sound_late.mp4"
ff -i "$T/m/base.mp4" -itsoffset 0.3 -i "$T/m/base.mp4" -map 0:v -map 1:a -c copy "$T/m/p3_small_offset.mp4"
cp "$T/m/p3_small_offset.mp4" "$T/m/p4_small_offset_cut.mp4"
show() { ffprobe -v error -show_entries stream=codec_type,start_time,duration -of csv=p=0 "$1" 2>/dev/null | tr '\n' ' '; }
prep() {  # $1 master, rest: extra args
  local m=$1; shift
  python3 "$ROOT/playout/prep.py" --config "$T/station/config.yaml" add "$T/m/$m" --force "$@" > "$T/o" 2>&1; local code=$?
  local id; id=$(echo "${m%.*}" | tr '_' '-')
  echo "$m $*"
  echo "    master (type,start,length): $(show "$T/m/$m")"
  echo "    prep exit $code: $(tail -c 330 "$T/o" | tr '\n' ' ' | sed "s#$T#<tmp>#g")"
  echo "    prepared: $(show "$T/station/library/$id.mp4")"
  rm -f "$T/station/library/$id.mp4"
}
prep p1_picture_late.mp4
prep p1_picture_late.mp4 --accept-length
prep p2_sound_late.mp4
prep p3_small_offset.mp4
prep p4_small_offset_cut.mp4 --cut 20 30

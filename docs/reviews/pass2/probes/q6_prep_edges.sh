#!/bin/bash
# Probe (new mechanism f): prep's cut range check, apad + -shortest, and the length check, on masters
# the author's tests do not make. Each case prints the master's stream lengths, prep's exit code and
# message, and the prepared file's stream lengths.
#   a. a normal 60 s master (picture and sound equal): does -shortest cut the end?
#   b. --cut 50 60 on that master: remove the last 10 s (an end-of-episode sponsor read)
#   c. --cut 50 60.3: the same, END typed a little past the end (allowed up to 0.5 s)
#   d. variable frame rate master (frames at uneven times), 20 s
#   e. MKV master: Matroska stores no per-stream length
#   f. sound 0.6 s longer than picture
#   g. master whose first video stream is a cover picture (MP4 attached_pic) and second is the video
# Needs ffmpeg/ffprobe. Writes only to a temporary folder. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/st/library" "$T/st/media" "$T/m"
printf "paths:\n  library_root: library\n" > "$T/st/config.yaml"
gen() { ffmpeg -v error -y "$@"; }
streams() { ffprobe -v error -show_entries stream=codec_type,duration -of csv=p=0 "$1" | tr '\n' ' '; }
prep() {
  local label=$1 master=$2; shift 2
  local id; id=$(echo "$label" | tr -cd 'a-z')
  echo "$label"
  echo "   master: $(streams "$master")"
  python3 "$ROOT/playout/prep.py" --config "$T/st/config.yaml" add "$master" --id "case-$id" "$@" > "$T/out" 2>&1
  echo "   prep exit $?: $(tr '\n' ' ' < "$T/out" | cut -c1-260)"
  [ -f "$T/st/library/case-$id.mp4" ] && echo "   library file: $(streams "$T/st/library/case-$id.mp4")"
}
gen -f lavfi -i testsrc2=size=640x360:rate=25:duration=60 -f lavfi -i sine=frequency=440:duration=60 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest "$T/m/normal.mp4"
prep "a. normal 60 s master" "$T/m/normal.mp4"
prep "b. cut 50 to 60 (to the end)" "$T/m/normal.mp4" --cut 50 60
prep "c. cut 50 to 60.3 (end typed just past the end)" "$T/m/normal.mp4" --cut 50 60.3
gen -f lavfi -i testsrc2=size=640x360:rate=30:duration=20 -f lavfi -i sine=frequency=330:duration=20 \
  -vf "setpts='if(lt(mod(N,10),5),N/30,N/30+0.02)/TB'" -fps_mode vfr -c:v libx264 -pix_fmt yuv420p -c:a aac "$T/m/vfr.mp4"
prep "d. variable frame rate 20 s" "$T/m/vfr.mp4"
gen -f lavfi -i testsrc2=size=640x360:rate=25:duration=30 -f lavfi -i sine=frequency=550:duration=30 \
  -c:v libx264 -pix_fmt yuv420p -c:a libopus "$T/m/master.mkv"
prep "e. mkv 30 s" "$T/m/master.mkv"
gen -f lavfi -i testsrc2=size=640x360:rate=25:duration=30 -f lavfi -i sine=frequency=660:duration=30.6 \
  -c:v libx264 -pix_fmt yuv420p -c:a aac "$T/m/longsound.mp4"
prep "f. sound 0.6 s longer" "$T/m/longsound.mp4"
gen -f lavfi -i color=c=red:size=320x320:duration=1 -frames:v 1 "$T/m/cover.png"
gen -f lavfi -i testsrc2=size=640x360:rate=25:duration=30 -f lavfi -i sine=frequency=770:duration=30 \
  -i "$T/m/cover.png" -map 2:v -map 0:v -map 1:a -c:v:0 png -c:v:1 libx264 -pix_fmt:v:1 yuv420p -c:a aac \
  -disposition:v:0 attached_pic "$T/m/cover.mp4" || echo "   (could not build the cover-art master)"
[ -f "$T/m/cover.mp4" ] && prep "g. cover picture as first video stream" "$T/m/cover.mp4"
echo "catalog:"; grep -E "id:|duration_s" "$T/st/catalog.yaml" | paste - - | sed 's/^/   /'

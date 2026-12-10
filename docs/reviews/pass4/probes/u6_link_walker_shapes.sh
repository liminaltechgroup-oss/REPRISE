#!/bin/bash
# Probe (3f): _link_problem, the walker that judges catalog files, against what the engine's container
# really sees. For each layout: the host check (exit and reason), the in-container check run.sh runs,
# and whether the container can open the file the catalog names (python3 open(), as the engine's user).
# A good layout must pass both checks; a bad one must fail both, for the same reason.
# Shapes: a relative link (control); a file named "..x.mp4"; a link to a folder written with a trailing
# slash; a chain of three links; a link whose target has ".." AFTER a folder link (the physical parent
# is not the lexical one; a decoy file sits where a lexical reading would land); a station reached
# through a link ABOVE the station folder, with a good link and with one that climbs out and back
# through that name; library_root written with ".." after a linked folder, the file behind it an
# absolute link.
# Temporary files under docs/reviews/pass4/scratch/. Run from the repo root:
#   bash docs/reviews/pass4/probes/u6_link_walker_shapes.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1
trap 'rm -rf "$T"' EXIT
clip() { ffmpeg -hide_banner -loglevel error -y -f lavfi -i "testsrc=size=160x120:rate=10" -f lavfi \
           -i "sine=frequency=$1" -t 2 -pix_fmt yuv420p "$2"; }
clip 440 "$T/good.mp4"; clip 880 "$T/decoy.mp4"

new_station() {   # $1: station folder; makes config, catalog (one episode, file $2), standby, library
  mkdir -p "$1/library" "$1/media" "$1/state"
  printf "cooldown_hours: 1\npaths:\n  library_root: %s\n" "${3:-library}" > "$1/config.yaml"
  printf -- "- id: e1\n  file: %s\n  duration_s: 2\n" "$2" > "$1/catalog.yaml"
  cp "$T/good.mp4" "$1/media/standby.mp4"
}
judge() {   # $1 label, $2 config path as given to the host, $3 station folder, $4 path inside the station
  local host_out host_code in_out in_code open
  host_out=$(python3 "$ROOT/playout/scheduler.py" --config "$2" check 2>&1); host_code=$?
  in_out=$(docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT":/playout:ro -v "$3":/station \
    --entrypoint python3 playout /playout/playout/scheduler.py --config /station/config.yaml check 2>&1); in_code=$?
  open=$(docker run --rm --user "$(id -u):$(id -g)" -v "$3":/station --entrypoint python3 playout -c \
    "import hashlib,sys; d=open('/station/$4','rb').read(); print('opens, ' + ('the GOOD clip' if hashlib.md5(d).hexdigest()==sys.argv[1] else 'ANOTHER file'))" \
    "$(md5sum "$T/good.mp4" | cut -d' ' -f1)" 2>&1 | tail -1)
  echo "$1"
  echo "    host check exit $host_code: $(echo "$host_out" | tail -1 | sed "s#$T#<tmp>#g" | cut -c1-200)"
  echo "    in-container check exit $in_code: $(echo "$in_out" | tail -1 | cut -c1-200)"
  echo "    container opens /station/$4: $open"
}

S="$T/a/station"; new_station "$S" e1.mp4; mkdir "$S/store"; cp "$T/good.mp4" "$S/store/e1.mp4"
ln -s ../store/e1.mp4 "$S/library/e1.mp4"
judge "a) control: library/e1.mp4 -> ../store/e1.mp4" "$S/config.yaml" "$S" library/e1.mp4

S="$T/b/station"; new_station "$S" "..x.mp4"; cp "$T/good.mp4" "$S/library/..x.mp4"
judge "b) a file named ..x.mp4" "$S/config.yaml" "$S" "library/..x.mp4"

S="$T/c/station"; new_station "$S" shelf/e1.mp4; mkdir "$S/store"; cp "$T/good.mp4" "$S/store/e1.mp4"
ln -s ../store/ "$S/library/shelf"
judge "c) library/shelf -> ../store/ (trailing slash), file shelf/e1.mp4" "$S/config.yaml" "$S" library/shelf/e1.mp4

S="$T/d/station"; new_station "$S" e1.mp4; mkdir -p "$S/store/x"; cp "$T/good.mp4" "$S/store/x/real.mp4"
ln -s two.mp4 "$S/library/e1.mp4"; ln -s ../store/three.mp4 "$S/library/two.mp4"; ln -s x/real.mp4 "$S/store/three.mp4"
judge "d) chain: e1.mp4 -> two.mp4 -> ../store/three.mp4 -> x/real.mp4" "$S/config.yaml" "$S" library/e1.mp4

S="$T/e/station"; new_station "$S" e1.mp4; mkdir -p "$S/store/sub" "$S/store/store"
cp "$T/good.mp4" "$S/store/store/e1.mp4"; cp "$T/decoy.mp4" "$S/store/e1.mp4"
ln -s store/sub "$S/shelf"; ln -s ../shelf/../store/e1.mp4 "$S/library/e1.mp4"
judge "e) shelf -> store/sub; library/e1.mp4 -> ../shelf/../store/e1.mp4 (physically store/store/e1.mp4)" "$S/config.yaml" "$S" library/e1.mp4

mkdir -p "$T/f/real"; ln -s real "$T/f/via"
S="$T/f/real/station"; new_station "$S" e1.mp4; mkdir "$S/store"; cp "$T/good.mp4" "$S/store/e1.mp4"
ln -s ../store/e1.mp4 "$S/library/e1.mp4"
judge "f1) station reached through a link above it (config given as via/station), good link" "$T/f/via/station/config.yaml" "$S" library/e1.mp4
rm "$S/library/e1.mp4"; ln -s ../../../via/station/store/e1.mp4 "$S/library/e1.mp4"
judge "f2) same station, library/e1.mp4 -> ../../../via/station/store/e1.mp4 (out and back by the link's name)" "$T/f/via/station/config.yaml" "$S" library/e1.mp4

S="$T/g/station"; new_station "$S" e1.mp4 "sub/../library"; mkdir -p "$S/inner/deeper" "$S/inner/library" "$S/store"
cp "$T/good.mp4" "$S/store/e1.mp4"; cp "$T/good.mp4" "$S/library/e1.mp4"
ln -s inner/deeper "$S/sub"; ln -s "$S/store/e1.mp4" "$S/inner/library/e1.mp4"
judge "g) library_root 'sub/../library', sub -> inner/deeper; inner/library/e1.mp4 is an ABSOLUTE link" "$S/config.yaml" "$S" "sub/../library/e1.mp4"

#!/bin/bash
# Probe (new mechanism e): does the station-folder strictness refuse setups that should work?
# Each case runs the host 'check' and the same in-container 'check --durations' command scripts/run.sh
# uses (copied from run.sh lines 35-36, station path computed the way run.sh does: cd && pwd).
#   a. station reached through a symlink
#   b. station path with spaces and non-ASCII letters
#   c. library_root written as "library/../library" (stays inside)
#   d. a library file that is a RELATIVE link to another file inside the station
#   e. a library file that is an ABSOLUTE link to another file inside the station
# Needs demo/ and the "playout" image. Temporary folders only. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fresh() { rm -rf "$1"; mkdir -p "$(dirname "$1")"; cp -r "$ROOT/demo" "$1"; rm -rf "$1/state" "$1/out"; mkdir -p "$1/state"; }
both() {   # label, station path as typed
  local label=$1 typed=$2 station
  station="$(cd "$typed" && pwd)"
  python3 "$ROOT/playout/scheduler.py" --config "$station/config.yaml" check > "$T/out_host" 2>&1; local h=$?
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT":/playout:ro -v "$station":/station \
    --entrypoint python3 playout /playout/playout/scheduler.py --config /station/config.yaml check --durations > "$T/out_cont" 2>&1
  local c=$?
  echo "$label: host check exit $h, in-container check exit $c"
  [ $h -ne 0 ] && echo "   host: $(sed "s#$T#<tmp>#g" "$T/out_host" | cut -c1-230)"
  [ $c -ne 0 ] && echo "   container: $(sed "s#$T#<tmp>#g" "$T/out_cont" | cut -c1-230)"
}
fresh "$T/real/station"; ln -s "$T/real/station" "$T/linked"
both "a. station through a symlink" "$T/linked"
fresh "$T/My Shows/Estaci$(printf '\xc3\xb3')n 1"
both "b. spaces and non-ASCII in the path" "$T/My Shows/Estaci$(printf '\xc3\xb3')n 1"
fresh "$T/c"; sed -i 's/^  library_root: .*/  library_root: library\/..\/library/' "$T/c/config.yaml"
both "c. library_root library/../library" "$T/c"
fresh "$T/d"; mkdir -p "$T/d/masters2"; mv "$T/d/library/demo-episode-1.mp4" "$T/d/masters2/"
ln -s ../masters2/demo-episode-1.mp4 "$T/d/library/demo-episode-1.mp4"
both "d. relative link to a file inside the station" "$T/d"
fresh "$T/e"; mkdir -p "$T/e/masters2"; mv "$T/e/library/demo-episode-1.mp4" "$T/e/masters2/"
ln -s "$T/e/masters2/demo-episode-1.mp4" "$T/e/library/demo-episode-1.mp4"
both "e. absolute link to a file inside the station" "$T/e"

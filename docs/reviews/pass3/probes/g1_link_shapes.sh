#!/bin/bash
# Probe (S4 and S7 fixes): link shapes the new checks do not walk.
#  a) S4: two ids, one file reached through a HARD link (no symlink anywhere).
#  b) S7: an episode file that is a RELATIVE link into a folder that is itself an ABSOLUTE link to
#     another folder inside the station. _absolute_link walks only the path as written in the catalog
#     (library/e1.mp4, library), never the folders the link leads through.
#  c) S7: a relative link that leaves the station folder by its own name and comes back
#     (library/e1.mp4 -> ../../<station-name>/store/e1.mp4).
# Each case: the host 'check', then the same check inside the engine image exactly as run.sh runs it.
# Needs the docker image "playout" (no container is left behind: docker run --rm).
# Run from the repo root: bash docs/reviews/pass3/probes/g1_link_shapes.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
BASE=$(mktemp -d); trap 'rm -rf "$BASE"' EXIT

station() {      # $1 folder: a station with e2 a normal file
  mkdir -p "$1/library" "$1/media" "$1/state" "$1/store"
  : > "$1/media/standby.mp4"
  printf "cooldown_hours: 96\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$1/config.yaml"
  : > "$1/library/e2.mp4"
}
host_check() { python3 "$ROOT/playout/scheduler.py" --config "$1/config.yaml" check 2>&1 | tail -1; echo "  host check exit ${PIPESTATUS[0]}"; }
inside_check() {
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT":/playout:ro -v "$1":/station \
    --entrypoint python3 playout /playout/playout/scheduler.py --config /station/config.yaml check 2>&1 | tail -1
  echo "  in-container check exit ${PIPESTATUS[0]}"
}

echo "== a) one file under two ids through a hard link"
S="$BASE/a"; station "$S"
: > "$S/library/e1.mp4"; ln "$S/library/e1.mp4" "$S/library/e1-encore.mp4"
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 3600\n- id: e1-encore\n  file: e1-encore.mp4\n  duration_s: 3600\n- id: e2\n  file: e2.mp4\n  duration_s: 3600\n" > "$S/catalog.yaml"
echo "  inode numbers: $(stat -c %i "$S/library/e1.mp4") $(stat -c %i "$S/library/e1-encore.mp4")"
host_check "$S"

echo "== b) relative link to a folder that is an absolute link inside the station"
S="$BASE/b"; station "$S"
mkdir -p "$S/real"; : > "$S/real/e1.mp4"
rmdir "$S/store"; ln -s "$S/real" "$S/store"                 # absolute link, stays inside the station
ln -s ../store/e1.mp4 "$S/library/e1.mp4"                    # relative link
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 3600\n- id: e2\n  file: e2.mp4\n  duration_s: 3600\n" > "$S/catalog.yaml"
echo "  store -> $(readlink "$S/store")   library/e1.mp4 -> $(readlink "$S/library/e1.mp4")"
host_check "$S"; inside_check "$S"

echo "== c) relative link that leaves the station by name and comes back"
S="$BASE/c"; station "$S"
: > "$S/store/e1.mp4"
ln -s "../../c/store/e1.mp4" "$S/library/e1.mp4"
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 3600\n- id: e2\n  file: e2.mp4\n  duration_s: 3600\n" > "$S/catalog.yaml"
echo "  library/e1.mp4 -> $(readlink "$S/library/e1.mp4")"
host_check "$S"; inside_check "$S"

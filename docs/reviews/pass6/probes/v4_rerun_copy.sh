#!/bin/bash
# Probe V4: run.sh started by root (sudo bash scripts/run.sh station).
# run.sh checks the station from inside a container made by inside(): `docker run --user 0:0` with Docker's
# default capabilities. The engine itself is created with `--cap-drop ALL`. Root with the default
# capabilities may open any file (CAP_DAC_OVERRIDE); root without them obeys the file's mode like anyone.
# So files of another user with mode 640 pass both of run.sh's checks and are not readable by the engine.
# This probe runs the same image the same two ways on one such file and asks the real scheduler code
# (present_episodes, which the engine's picks and check --durations use) and a plain open().
# Needs the image "playout". Uses only the scratch folder of docs/reviews/pass5 and removes what it made.
# Run from the repo root: bash docs/reviews/pass5/probes/v4_root_check_vs_engine_caps.sh
set -u
ROOT="$(pwd)"
T="$ROOT/docs/reviews/pass6/scratch/v4.$$"
mkdir -p "$T/lib" || exit 1
printf 'x' > "$T/lib/e1.mp4"
cleanup() {
  docker run --rm --user 0 --entrypoint sh -v "$T":/t playout -c "chown -R $(id -u):$(id -g) /t" >/dev/null 2>&1
  rm -rf "$T"
}
trap cleanup EXIT
# A file of another user (uid 12345, group 12345), mode 640, as a shared media folder often has.
docker run --rm --user 0 --entrypoint sh -v "$T/lib":/lib2 playout -c "chown 12345:12345 /lib2/e1.mp4; chmod 640 /lib2/e1.mp4" >/dev/null
ls -ln "$T/lib/e1.mp4" | awk '{print "file:", $1, $3":"$4}'
CODE_PY='
import sys
sys.path.insert(0, "/playout")
from pathlib import Path
from playout import scheduler as s
e = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=1.0)
kept = s.present_episodes([e], Path("/media2"))
try:
    open("/media2/e1.mp4", "rb").read(1); opened = "opens"
except OSError as exc:
    opened = f"cannot open ({exc.strerror})"
print(f"present_episodes keeps {len(kept)} of 1; open(): {opened}")
'
echo -n "as run.sh's inside() runs it (root, default capabilities):  "
docker run --rm --user 0:0 -e HOME=/tmp -v "$ROOT":/playout:ro -v "$T/lib":/media2 --entrypoint python3 playout -c "$CODE_PY"
echo -n "as the engine runs (root, --cap-drop ALL, no-new-privileges): "
docker run --rm --user 0:0 --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp -v "$ROOT":/playout:ro \
  -v "$T/lib":/media2 --entrypoint python3 playout -c "$CODE_PY"
# Part 2 (U1 question): --group-add with gids that have no name, a very large gid, and 300 groups at once.
ARGS=(); for g in $(seq 5000 5299); do ARGS+=(--group-add "$g"); done
echo -n "300 groups plus nameless and large gids: "
docker run --rm --user "$(id -u):$(id -g)" --group-add 4242 --group-add 2000000000 "${ARGS[@]}" --entrypoint sh playout \
  -c 'set -- $(id -G); echo "the process has $# groups, among them: $(id -G | tr " " "\n" | grep -E "^(4242|2000000000|5299)$" | tr "\n" " ")"'
echo "docker exit $?"

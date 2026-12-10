#!/bin/bash
# Probe (3a): os.access in present_episodes, host versus container.
# A library whose files the host user reads through a SUPPLEMENTARY group (here: group "users", gid 100,
# owner another uid, mode 640; the usual shape of a shared media folder). The engine's container runs
# with --user uid:gid only, so it has no supplementary groups and cannot read those files.
# Case A: 7 of the 8 demo files are like that, 1 is the host user's own. Case B: all 8.
# Shows: host check, run.sh's exit and every line it prints, what aired in 60 s, the watchdog, the report.
# Needs scripts/dev/make_demo.sh first. Container name playout-review, removed at the end.
# Temporary files live under docs/reviews/pass4/scratch/. Run from the repo root:
#   bash docs/reviews/pass4/probes/u3_group_readable_library.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1
cleanup() {
  docker rm -f playout-review >/dev/null 2>&1
  docker run --rm --user 0 --entrypoint sh -v "$T":/t python:3.10-slim -c "chown -R $(id -u):$(id -g) /t" >/dev/null 2>&1
  rm -rf "$T"
}
trap cleanup EXIT
GROUP_ID=100
id -G | tr ' ' '\n' | grep -qx "$GROUP_ID" || { echo "this user is not in group $GROUP_ID; pick another"; exit 1; }

run_case() {
  local label=$1 pattern=$2
  docker rm -f playout-review >/dev/null 2>&1
  docker run --rm --user 0 --entrypoint sh -v "$T":/t python:3.10-slim -c "chown -R $(id -u):$(id -g) /t" >/dev/null 2>&1
  rm -rf "$T/station"
  cp -r "$ROOT/demo" "$T/station"; rm -rf "$T/station/state/"* "$T/station/out/"* 2>/dev/null
  printf "STREAM_URL=rtmp://127.0.0.1:1/live\nSTREAM_KEY=probe-key\nPLAYOUT_TEST_FILE=/station/out/stream.ts\n" > "$T/station/.env"
  chmod 600 "$T/station/.env"
  docker run --rm --user 0 --entrypoint sh -v "$T/station/library":/media2 python:3.10-slim -c \
    "for f in /media2/$pattern; do chown 12345:$GROUP_ID \"\$f\"; chmod 640 \"\$f\"; done" >/dev/null
  echo "=== case $label: library files (owner:group mode):"
  stat -c '    %u:%g %a %n' "$T/station/library/"*.mp4 | sed "s#$T#<tmp>#g"
  python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check > "$T/o" 2>&1
  echo "host 'check' (as $(id -un), groups include $GROUP_ID): exit $? : $(sed "s#$T#<tmp>#g" "$T/o")"
  ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$T/station" > "$T/o" 2>&1
  echo "run.sh: exit $? ; everything it printed:"; sed "s#$T#<tmp>#g" "$T/o" | sed 's/^/    /'
  if docker container inspect playout-review >/dev/null 2>&1; then
    sleep 60
    python3 - "$T/station/state/history.db" <<'EOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
rows = c.execute("SELECT episode_id, aired_at IS NOT NULL FROM plays ORDER BY seq").fetchall()
aired = [r[0] for r in rows if r[1]]
print(f"history after 60 s: {len(rows)} picks, {len(aired)} aired, distinct episodes aired: {sorted(set(aired))}")
EOF
    echo "engine log lines 'skipping ... not readable': $(docker logs playout-review 2>&1 | grep -c 'not readable by this user')"
    ENGINE_CONTAINER=playout-review python3 "$ROOT/playout/watchdog.py" --config "$T/station/config.yaml" --once > "$T/w" 2>&1
    echo "watchdog --once (host): exit $? : $(grep -c ALERT "$T/w") alerts"
    python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" report --hours 1 > "$T/r" 2>&1
    echo "report: exit $? : $(cat "$T/r")"
  fi
}
run_case "A (7 of 8 group-readable only)" "demo-episode-[2-8].mp4"
run_case "B (all 8 group-readable only)" "*.mp4"

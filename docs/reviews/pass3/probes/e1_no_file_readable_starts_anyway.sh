#!/bin/bash
# Probe (S3 fix): run.sh now treats 'check --durations' as a warning. What if NO library file can be
# read by the engine? The run.sh comment says the in-container check "catches anything the engine
# cannot reach (another disk, a link leading outside, permissions)". Here every episode file is made
# unreadable to the engine's user (chmod 000: present, but cannot be opened; the same as files
# copied in by another user with private permissions).
# Then: run.sh, 100 s of the real engine (writing to a file instead of YouTube), the real watchdog
# once, and the history the engine left.
# Uses a copy of demo/ (run scripts/dev/make_demo.sh first) and the container name playout-review,
# which is removed at the end. Run from the repo root: bash docs/reviews/pass3/probes/e1_no_file_readable_starts_anyway.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d)
cleanup() { docker rm -f playout-review >/dev/null 2>&1; chmod -R u+rwX "$T" 2>/dev/null; rm -rf "$T"; }
trap cleanup EXIT
cp -r "$ROOT/demo" "$T/station"; rm -rf "$T/station/state/"* "$T/station/out/"* 2>/dev/null
printf "STREAM_URL=rtmp://127.0.0.1:1/live\nSTREAM_KEY=probe-key\nPLAYOUT_TEST_FILE=/station/out/stream.ts\n" > "$T/station/.env"
chmod 600 "$T/station/.env"
chmod 000 "$T/station/library/"*.mp4
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check > "$T/o" 2>&1
echo "host 'check': exit $? : $(sed "s#$T#<tmp>#g" "$T/o")"
ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$T/station" > "$T/o" 2>&1
echo "run.sh: exit $? :"; sed "s#$T#<tmp>#g" "$T/o" | sed 's/^/    /'
sleep 100
echo "engine running after 100 s: $(docker container inspect -f '{{.State.Running}}' playout-review 2>/dev/null)"
python3 - "$T/station/state/history.db" <<'EOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
rows, aired = c.execute("SELECT COUNT(*), COUNT(aired_at) FROM plays").fetchone()
first, last = c.execute("SELECT MIN(picked_at), MAX(picked_at) FROM plays").fetchone()
print(f"history after 100 s: {rows} picks, {aired} with an on-air report"
      + (f", one pick every {(last - first) / max(rows - 1, 1):.1f} s" if rows > 1 else ""))
EOF
echo "episode lines in the engine log: $(docker logs playout-review 2>&1 | grep -c 'scheduler: annotate')," \
     "failed to play: $(docker logs playout-review 2>&1 | grep -ciE 'failed|could not|error' )"
docker logs playout-review 2>&1 | grep -iE 'fail|error|denied' | head -3 | sed 's/^/    log: /'
ENGINE_CONTAINER=playout-review python3 "$ROOT/playout/watchdog.py" --config "$T/station/config.yaml" --once > "$T/w" 2>&1
echo "watchdog --once: exit $? :"; sed "s#$T#<tmp>#g" "$T/w" | sed 's/^/    /'
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" report --hours 1 2>&1 | sed 's/^/report: /'

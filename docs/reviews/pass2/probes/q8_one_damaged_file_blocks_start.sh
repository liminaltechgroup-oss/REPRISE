#!/bin/bash
# Probe (new mechanism g): run.sh now runs 'check --durations' inside the container at every start,
# and that check fails the whole station when ANY one enabled file cannot be measured. The README
# says a damaged library file "does not stop the stream" and is skipped by the engine; through
# run.sh, one damaged file now stops the stream from being started at all.
# Damage is made exactly as the repo's own scripts/dev/audit_probe.sh P7 makes it (4000 random bytes).
# Uses a copy of demo/ (run scripts/dev/make_demo.sh first) and the container name playout-review.
# run.sh stops before starting any engine, so nothing is left running. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp -r "$ROOT/demo" "$T/station"; rm -f "$T/station/state/"* "$T/station/out/"* 2>/dev/null
printf "STREAM_URL=rtmp://127.0.0.1:1/live\nSTREAM_KEY=probe-key\n" > "$T/station/.env"; chmod 600 "$T/station/.env"
head -c 4000 /dev/urandom > "$T/station/library/demo-episode-3.mp4"
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check > "$T/o" 2>&1
echo "host 'check': exit $? : $(cat "$T/o")"
python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" check --durations > "$T/o" 2>&1
echo "host 'check --durations': exit $? : $(sed "s#$T#<tmp>#g" "$T/o")"
ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$T/station" > "$T/o" 2>&1
echo "run.sh: exit $? : $(sed "s#$T#<tmp>#g" "$T/o" | tr '\n' ' ')"
echo "container playout-review exists afterwards: $(docker container inspect playout-review >/dev/null 2>&1 && echo yes || echo no)"

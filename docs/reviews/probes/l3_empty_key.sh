#!/bin/bash
# Live probe: STREAM_KEY present but empty in .env. scripts/run.sh accepts it (it only looks for the
# placeholder and for quotes), the engine shuts itself down at once, Docker's restart policy brings it
# back, and the watchdog (real loop, local webhook) is asked to notice. Nothing leaves this machine.
# Uses the container name "playout" exactly as run.sh does; refuses to run if one exists.
# Needs scripts/dev/make_demo.sh first. Takes about 3 minutes. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
[ -f "$ROOT/demo/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
if docker container inspect playout >/dev/null 2>&1; then echo "a container named playout exists; not touching it" >&2; exit 1; fi
T=$(mktemp -d); ST="$T/station"; ALERTS="$T/alerts.txt"; : > "$ALERTS"
cleanup() { [ -n "${WATCH:-}" ] && kill "$WATCH" 2>/dev/null; [ -n "${HOOK:-}" ] && kill "$HOOK" 2>/dev/null
            docker rm -f playout >/dev/null 2>&1; rm -rf "$T"; }
trap cleanup EXIT
cp -r "$ROOT/demo" "$ST"; rm -rf "$ST/state/"* "$ST/out/"* "$ST/masters"
printf "STREAM_URL=rtmp://127.0.0.1:19359/live\nSTREAM_KEY=\nOVERLAY=1\n" > "$ST/.env"; chmod 600 "$ST/.env"
bash "$ROOT/scripts/run.sh" "$ST"; echo "run.sh exit $?"
python3 "$ROOT/scripts/dev/hook_server.py" 19358 "$ALERTS" & HOOK=$!
sleep 1
ENGINE_CONTAINER=playout ALERT_WEBHOOK=http://127.0.0.1:19358/hook WATCH_INTERVAL_S=10 STALL_GRACE_S=60 REPORT_HOUR=99 \
  python3 "$ROOT/playout/watchdog.py" --config "$ST/config.yaml" > "$T/watchdog.log" 2>&1 & WATCH=$!
sleep 170
echo "after 170 s: container restarts $(docker inspect -f '{{.RestartCount}}' playout), state $(docker inspect -f '{{.State.Status}}' playout)"
echo "engine log: $(docker logs playout 2>&1 | grep -c 'STREAM_URL and STREAM_KEY must both be set') x 'STREAM_URL and STREAM_KEY must both be set'"
echo "watchdog actions: $(grep -c 'engine stopped' "$T/watchdog.log") start, $(grep -c 'engine hung' "$T/watchdog.log") restart; alerts delivered: $(wc -l < "$ALERTS")"
cut -c1-160 "$ALERTS"; tail -3 "$T/watchdog.log" | cut -c1-160

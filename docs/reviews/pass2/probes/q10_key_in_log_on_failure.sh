#!/bin/bash
# Probe (fresh hunt, secrets): does the stream key reach the engine log when the ingest cannot be
# reached? scripts/dev/live_run.sh checks the log only while the upload works. Here the ingest
# address is a closed local port, so every connection attempt fails, for 25 s.
# Starts the real engine through scripts/run.sh under the name playout-review on a copy of demo/,
# then removes it. Needs demo/ and the "playout" image. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d); trap 'docker rm -f playout-review >/dev/null 2>&1; rm -rf "$T"' EXIT
cp -r "$ROOT/demo" "$T/station"; rm -f "$T/station/state/"* "$T/station/out/"* 2>/dev/null
KEY="zq7x-SECRETKEY-r2d9"
printf "STREAM_URL=rtmp://127.0.0.1:1/live2\nSTREAM_KEY=%s\nOVERLAY=1\nVIDEO_KBPS=6000\n" "$KEY" > "$T/station/.env"
chmod 600 "$T/station/.env"
docker rm -f playout-review >/dev/null 2>&1
ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$T/station" > "$T/o" 2>&1
echo "run.sh exit $?"
sleep 25
LOG=$(docker logs playout-review 2>&1)
echo "engine log lines: $(printf '%s\n' "$LOG" | wc -l); lines containing the key: $(printf '%s\n' "$LOG" | grep -c "$KEY")"
printf '%s\n' "$LOG" | grep "$KEY" | head -3 | sed "s/$KEY/<KEY>/g" | cut -c1-220
echo "docker inspect shows the key in Config.Env: $(docker inspect -f '{{json .Config.Env}}' playout-review | grep -c "$KEY")"

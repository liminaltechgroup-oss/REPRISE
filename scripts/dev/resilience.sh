#!/bin/bash
# Resilience proof on the demo station, over a local RTMP link (nothing leaves this machine):
#   A. normal streaming              B. receiver gone, then back (network loss)
#   C. config broken, then fixed (standby clip carries the stream; watchdog reports, does not restart)
#   D. catalog broken, then fixed (episodes keep airing from the last good catalog)
#   E. engine stopped; watchdog starts it; picks the engine never played are dropped from history
# Takes about 5 minutes. Run scripts/dev/make_demo.sh first. Exit code 0 only if every check passes.
cd "$(dirname "$0")/../.." || exit 1
DEMO="$PWD/demo"; OUT="$DEMO/out"; URL="rtmp://127.0.0.1:19350/live"
[ -f "$DEMO/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
rm -f "$OUT"/*.flv "$OUT"/*.log "$OUT"/*.png "$DEMO/state/history.db" "$DEMO/state/catalog.last-good.yaml"
docker image inspect playout >/dev/null 2>&1 || docker build -q -t playout . >/dev/null
docker rm -f playout-demo >/dev/null 2>&1
FAILED=0
check() { if [ "$1" = "$2" ]; then echo "   PASS  $3"; else echo "   FAIL  $3 (got $1, wanted $2)"; FAILED=1; fi; }
atleast() { if [ "$1" -ge "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at least $2)"; FAILED=1; fi; }

listen() { ffmpeg -v error -listen 1 -i "$URL/demo" -c copy -y "$OUT/$1.flv" > "$OUT/$1.log" 2>&1 & echo $!; }
# Stop a receiver and wait until it has finished writing its file.
stop() { kill "$1" 2>/dev/null; while kill -0 "$1" 2>/dev/null; do sleep 0.2; done; }
# Whole seconds of picture received and gaps over 100 ms, from packet timestamps
# (a killed receiver leaves no duration in the file header).
seconds() { ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT/$1.flv" 2>/dev/null \
  | awk 'NR==1 {f=$1} {p=$1} END {printf "%d", p-f}'; }
gaps() { ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT/$1.flv" 2>/dev/null \
  | awk 'NR>1 && $1-p>0.1 {n++} {p=$1} END {print n+0}'; }
damage() { ffmpeg -v error -i "$OUT/$1.flv" -f null - 2>&1 | wc -l; }
enginelog() { docker logs playout-demo > "$OUT/engine.log" 2>&1; }
count() { grep -c "$1" "$OUT/engine.log"; }
# A short grace period, so "did not restart" is a real result and not just the watchdog waiting.
watchdog() { STALL_GRACE_S=15 ENGINE_CONTAINER=playout-demo python3 playout/watchdog.py --config "$DEMO/config.yaml" --once > "$OUT/watchdog.log" 2>&1; }

echo "A. normal streaming"
A=$(listen a); sleep 1
docker run -d --name playout-demo --restart unless-stopped --network host --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -v "$PWD":/playout:ro -v "$DEMO":/station -e PLAYOUT_STATION=/station \
  -e STREAM_URL="$URL" -e STREAM_KEY=demo -e OVERLAY=1 playout >/dev/null
sleep 35; stop "$A"
atleast "$(seconds a)" 25 "receiver got a continuous stream, seconds"
check "$(gaps a)" 0 "no gaps"; check "$(damage a)" 0 "no decode errors"

echo "B. receiver gone for 20 s, then back"
sleep 20
B=$(listen b); sleep 35; stop "$B"
atleast "$(seconds b)" 25 "engine reconnected by itself, seconds received"
check "$(gaps b)" 0 "no gaps"; check "$(damage b)" 0 "no decode errors"

echo "C. config broken for 50 s, then repaired"
C=$(listen c); sleep 12
STARTED=$(docker inspect -f '{{.State.StartedAt}}' playout-demo)
enginelog; FAILS_BEFORE=$(count 'scheduler failed'); PICKS_BEFORE=$(count 'scheduler: annotate')
mv "$DEMO/config.yaml" "$DEMO/config.off"
sleep 40
watchdog; WATCH_EXIT=$?
check "$WATCH_EXIT" 1 "watchdog flags the problem"
atleast "$(grep -c 'Playout config problem: file not found' "$OUT/watchdog.log")" 1 "watchdog names the real cause"
check "$(docker inspect -f '{{.State.StartedAt}}' playout-demo)" "$STARTED" "watchdog did not restart the engine"
sleep 10
mv "$DEMO/config.off" "$DEMO/config.yaml"
sleep 45; stop "$C"; enginelog
atleast "$(seconds c)" 95 "stream stayed up across the break, seconds received"
check "$(gaps c)" 0 "no gaps"; check "$(damage c)" 0 "no decode errors"
atleast $(( $(count 'scheduler failed') - FAILS_BEFORE )) 1 "scheduler failures were logged"
atleast $(( $(count 'scheduler: annotate') - PICKS_BEFORE )) 2 "episodes resumed after repair"
check "$(docker inspect -f '{{.RestartCount}}' playout-demo)" 0 "engine never restarted"

echo "D. catalog broken for 40 s, then repaired"
enginelog; FAILS_BEFORE=$(count 'scheduler failed'); PICKS_BEFORE=$(count 'scheduler: annotate')
cp "$DEMO/catalog.yaml" "$DEMO/catalog.keep"
printf -- "- id: 'broken entry'\n  file: [unclosed\n" > "$DEMO/catalog.yaml"
sleep 40
watchdog; check "$?" 1 "watchdog flags the broken catalog"
atleast "$(grep -c 'Playout config problem: invalid YAML' "$OUT/watchdog.log")" 1 "watchdog names the real cause"
enginelog
check $(( $(count 'scheduler failed') - FAILS_BEFORE )) 0 "no pick failed while the catalog was broken"
atleast $(( $(count 'scheduler: annotate') - PICKS_BEFORE )) 2 "episodes kept airing from the last good catalog"
mv "$DEMO/catalog.keep" "$DEMO/catalog.yaml"
watchdog; check "$?" 0 "watchdog is satisfied after the repair"

echo "E. engine stopped; watchdog acts; history stays truthful"
docker stop -t 5 playout-demo >/dev/null
watchdog; check "$?" 1 "watchdog reported that it acted"
check "$(docker inspect -f '{{.State.Running}}' playout-demo)" true "engine is running again"
sleep 25
watchdog; check "$?" 0 "second check finds it healthy"
enginelog
eval "$(python3 scripts/dev/station_facts.py "$DEMO" "$OUT/engine.log")"
atleast "$aired" 12 "episodes reported on air across the whole run"
atleast "$dropped" 1 "the pick fetched before the stop, never played, was dropped"
docker rm -f playout-demo >/dev/null 2>&1

python3 playout/scheduler.py --config "$DEMO/config.yaml" report --hours 1
check "$?" 0 "no repeats inside the window"
[ "$FAILED" = 0 ] && echo "RESILIENCE: ALL PASS" || echo "RESILIENCE: FAILURES ABOVE"
exit "$FAILED"

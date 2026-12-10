#!/bin/bash
# Run the engine against the demo station for N seconds, writing the stream to a file,
# then verify the result. Usage: run_demo.sh [seconds] [overlay 0|1]
# Exit code 0 only if every check passes.
cd "$(dirname "$0")/../.." || exit 1
SECONDS_TO_RUN="${1:-100}"
OVERLAY="${2:-1}"
DEMO="$PWD/demo"; OUT="$DEMO/out"
[ -f "$DEMO/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
docker image inspect playout >/dev/null 2>&1 || docker build -q -t playout . >/dev/null
rm -f "$OUT/test.flv" "$DEMO/state/history.db" "$OUT/engine.log"
docker rm -f playout-demo >/dev/null 2>&1
timeout "$SECONDS_TO_RUN" docker run --rm --name playout-demo --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD":/playout:ro -v "$DEMO":/station \
  -e PLAYOUT_STATION=/station -e OVERLAY="$OVERLAY" -e PLAYOUT_TEST_FILE=/station/out/test.flv \
  playout > "$OUT/engine.log" 2>&1
docker rm -f playout-demo >/dev/null 2>&1
FAILED=0
check() { if [ "$1" = "$2" ]; then echo "   PASS  $3"; else echo "   FAIL  $3 (got $1, wanted $2)"; FAILED=1; fi; }
atleast() { if [ "$1" -ge "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at least $2)"; FAILED=1; fi; }
atmost() { if [ "$1" -le "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at most $2)"; FAILED=1; fi; }
eval "$(python3 scripts/dev/station_facts.py "$DEMO" "$OUT/engine.log")"
LENGTH=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/test.flv" | cut -d. -f1)
GAPS=$(ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT/test.flv" \
  | awk 'NR>1 && $1-p>0.1 {n++} {p=$1} END {print n+0}')
DAMAGE=$(ffmpeg -v error -i "$OUT/test.flv" -f null - 2>&1 | wc -l)
SILENCE=$(ffmpeg -v info -i "$OUT/test.flv" -af silencedetect=noise=-50dB:d=0.3 -vn -f null - 2>&1 | grep -c silence_start)
ERRORS=$(grep -iE "exception|Runtime_error|severe|critical" "$OUT/engine.log" | grep -vc "liq-cache")
atleast "${LENGTH:-0}" $((SECONDS_TO_RUN - 12)) "stream length, seconds"
atleast "$picks" $((SECONDS_TO_RUN / 25)) "episodes picked"
atleast "$aired" $((SECONDS_TO_RUN / 25 - 1)) "episodes reported on air"
atleast "$(grep -c "bumpers.*Prepared" "$OUT/engine.log")" 1 "bumpers played between episodes"
atmost "$waiting" 1 "picks still waiting to air"
check "$GAPS" 0 "no timestamp gaps over 100 ms"
check "$DAMAGE" 0 "no decode errors"
check "$SILENCE" 0 "no audio dropouts over 0.3 s"
check "$ERRORS" 0 "no errors in the engine log"
atmost "$standby_switches" 1 "standby clip used at most once (start-up)"
check "$aired_report_failures" 0 "every on-air report reached the scheduler"
python3 playout/scheduler.py --config "$DEMO/config.yaml" report --hours 1
check "$?" 0 "no repeats inside the window"
[ "$FAILED" = 0 ] && echo "DEMO RUN: ALL PASS" || { echo "DEMO RUN: FAILURES ABOVE"; grep -iE "exception|Runtime_error|severe|critical" "$OUT/engine.log" | grep -v liq-cache | head -5; }
exit "$FAILED"

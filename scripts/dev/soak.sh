#!/bin/bash
# Soak: run the engine on the demo station for N minutes (default 12) writing 1080p30 to a file,
# sampling CPU and memory, then check the whole output. Dozens of joins, since demo episodes are short.
# Run scripts/dev/make_demo.sh first. Exit code 0 only if every check passes.
cd "$(dirname "$0")/../.." || exit 1
MINUTES="${1:-12}"; DEMO="$PWD/demo"; OUT="$DEMO/out"
[ -f "$DEMO/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
rm -f "$OUT/soak.flv" "$OUT/soak.log" "$OUT/soak_stats.txt" "$DEMO/state/history.db"
docker rm -f playout-soak >/dev/null 2>&1
docker run -d --name playout-soak --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/playout:ro -v "$DEMO":/station \
  -e PLAYOUT_STATION=/station -e OVERLAY=1 -e PLAYOUT_TEST_FILE=/station/out/soak.flv playout >/dev/null
for _ in $(seq 1 $((MINUTES * 2))); do
  sleep 30
  docker stats --no-stream --format '{{.CPUPerc}} {{.MemUsage}}' playout-soak | tr -d '%' | awk '{print $1, $2}' >> "$OUT/soak_stats.txt"
done
docker logs playout-soak > "$OUT/soak.log" 2>&1
docker stop -t 5 playout-soak >/dev/null; docker rm -f playout-soak >/dev/null 2>&1
FAILED=0
check() { if [ "$1" = "$2" ]; then echo "   PASS  $3"; else echo "   FAIL  $3 (got $1, wanted $2)"; FAILED=1; fi; }
atleast() { if [ "$1" -ge "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at least $2)"; FAILED=1; fi; }
atmost() { if [ "$1" -le "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at most $2)"; FAILED=1; fi; }
eval "$(python3 scripts/dev/station_facts.py "$DEMO" "$OUT/soak.log")"
VLAST=$(ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT/soak.flv" | tail -1)
ALAST=$(ffprobe -v error -select_streams a -show_entries packet=pts_time -of csv=p=0 "$OUT/soak.flv" | tail -1)
DRIFT_MS=$(awk -v v="$VLAST" -v a="$ALAST" 'BEGIN {d = (v - a) * 1000; if (d < 0) d = -d; printf "%d", d}')
GAPS=$(ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$OUT/soak.flv" | awk 'NR>1 && $1-p>0.1 {n++} {p=$1} END {print n+0}')
FRAMES=$(ffprobe -v error -select_streams v -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$OUT/soak.flv")
EXPECTED=$(awk -v v="$VLAST" 'BEGIN {printf "%d", v * 30}')
CPU_AVG=$(awk '{s += $1; n++} END {printf "%d", s / n}' "$OUT/soak_stats.txt")
CPU_MAX=$(sort -n "$OUT/soak_stats.txt" | tail -1 | awk '{printf "%d", $1}')
MEM_FIRST=$(sed -n '2p' "$OUT/soak_stats.txt" | awk '{print $2}'); MEM_LAST=$(tail -1 "$OUT/soak_stats.txt" | awk '{print $2}')
tomib() { echo "$1" | awk '/GiB/ {printf "%d", $1 * 1024; next} {printf "%d", $1}'; }
atleast "$(printf '%.0f' "$VLAST")" $((MINUTES * 60 - 30)) "stream length, seconds"
atleast "$aired" $((MINUTES * 60 / 25)) "episodes aired (two joins each, with the bumper)"
check "$GAPS" 0 "no timestamp gaps over 100 ms"
check "$(ffmpeg -v error -i "$OUT/soak.flv" -f null - 2>&1 | wc -l)" 0 "no decode errors"
check "$(ffmpeg -v info -i "$OUT/soak.flv" -af silencedetect=noise=-50dB:d=0.3 -vn -f null - 2>&1 | grep -c silence_start)" 0 "no audio dropouts over 0.3 s"
atmost "$DRIFT_MS" 150 "picture and sound end within 150 ms of each other, ms"
atmost $(( FRAMES > EXPECTED ? FRAMES - EXPECTED : EXPECTED - FRAMES )) 45 "frame count matches 30 per second, frames off"
atmost "$standby_switches" 1 "standby clip used at most once (start-up)"
check "$aired_report_failures" 0 "every on-air report reached the scheduler"
check "$(grep -ciE 'catchup|too high' "$OUT/soak.log")" 0 "engine never fell behind real time"
check "$(grep -iE 'exception|Runtime_error|severe|critical' "$OUT/soak.log" | grep -vc liq-cache)" 0 "no errors in the engine log"
atmost "$(tomib "$MEM_LAST")" $(( $(tomib "$MEM_FIRST") * 3 / 2 + 50 )) "memory did not grow (MiB at end; started at $(tomib "$MEM_FIRST"))"
python3 playout/scheduler.py --config "$DEMO/config.yaml" report --hours 2
check "$?" 0 "no repeats inside the window"
echo "   INFO  CPU: average $CPU_AVG percent of one core, peak $CPU_MAX percent (100 = one full core), on $(nproc) cores: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2 | xargs)"
[ "$FAILED" = 0 ] && echo "SOAK: ALL PASS" || echo "SOAK: FAILURES ABOVE"
exit "$FAILED"

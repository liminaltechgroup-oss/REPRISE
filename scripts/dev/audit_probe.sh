#!/bin/bash
# Audit probes for version 0.2. Each probe re-tests a weakness found in the 0.1 audit, or hunts
# for a new one, against the real commands. Run scripts/dev/make_demo.sh first.
# Exit code 0 only if every probe passes.
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"; DEMO="$ROOT/demo"; OUT="$DEMO/out"; T=$(mktemp -d)
FAILED=0
check() { if [ "$1" = "$2" ]; then echo "   PASS  $3"; else echo "   FAIL  $3 (got $1, wanted $2)"; FAILED=1; fi; }
atleast() { if [ "$1" -ge "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at least $2)"; FAILED=1; fi; }
sched() { python3 "$ROOT/playout/scheduler.py" "$@"; }
station() {   # station NAME COUNT -> builds $T/NAME with COUNT fake episodes
  mkdir -p "$T/$1/library" "$T/$1/media"; : > "$T/$1/media/standby.mp4"; : > "$T/$1/catalog.yaml"
  for n in $(seq 1 "$2"); do : > "$T/$1/library/e$n.mp4"; printf -- "- id: e%s\n  file: e%s.mp4\n  duration_s: 60\n" "$n" "$n" >> "$T/$1/catalog.yaml"; done
  printf "cooldown_hours: 100\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$T/$1/config.yaml"
}

echo "P1 (was M1) quoted enabled: 'false' must be refused, with the episode named"
station p1 2; printf -- "- id: e9\n  file: e1.mp4\n  duration_s: 60\n  enabled: 'false'\n" >> "$T/p1/catalog.yaml"
sched --config "$T/p1/config.yaml" check > "$T/o" 2>&1; check "$?" 2 "check exits 2"
check "$(grep -c 'episode e9: enabled must be true or false' "$T/o")" 1 "message names the episode and the fix"

echo "P2 (was L1) unsafe episode id must be refused"
station p2 1; printf -- "- id: 'ep\"1,x=y'\n  file: e1.mp4\n  duration_s: 60\n" >> "$T/p2/catalog.yaml"
sched --config "$T/p2/config.yaml" next > "$T/o" 2>&1; check "$?" 2 "next exits 2 and hands the engine nothing"
check "$(grep -c annotate "$T/o")" 0 "no engine line printed"

echo "P3 (was M2) start-up check with no playable file"
station p3 2; rm "$T/p3/library"/*.mp4
printf "STREAM_URL=rtmp://example.invalid/live\nSTREAM_KEY=abc\n" > "$T/p3/.env"; chmod 600 "$T/p3/.env"
bash "$ROOT/scripts/run.sh" "$T/p3" > "$T/o" 2>&1; check "$?" 1 "run.sh refuses to start"
check "$(grep -c 'none of the 2 enabled episodes has its file' "$T/o")" 1 "and says why"

echo "P4 (was L5) quoted value in .env"
station p4 2; printf "STREAM_URL=rtmp://example.invalid/live\nSTREAM_KEY=\"abc\"\n" > "$T/p4/.env"
bash "$ROOT/scripts/run.sh" "$T/p4" > "$T/o" 2>&1; check "$?" 1 "run.sh refuses to start"
check "$(grep -c 'remove the quotes' "$T/o")" 1 "and says why"
check "$(docker ps -a --format '{{.Names}}' | grep -c '^playout$')" 0 "no engine container was created by these probes"

echo "P5 (was L2) 40 simultaneous picks"
station p5 50
for i in $(seq 1 40); do sched --config "$T/p5/config.yaml" next --plain >> "$T/picks" 2>> "$T/pick_errors" & done; wait
check "$(wc -l < "$T/picks")" 40 "all 40 answered"; check "$(sort -u "$T/picks" | wc -l)" 40 "all 40 distinct"

echo "P6 (was M3, L3, cut) real clips through prep"
mkdir -p "$T/p6"; printf "cooldown_hours: 1\npaths:\n  library_root: library\nformat:\n  width: 320\n  height: 240\n  fps: 10\n  video_kbps: 300\n" > "$T/p6/config.yaml"
ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10 -f lavfi -i sine -t 4 "$T/m.mp4"
ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10 -f lavfi -i sine -t 9 "$T/long.mp4"
ffmpeg -v error -y -f lavfi -i testsrc=size=320x240:rate=10 -t 2 -an "$T/silent.mp4"
LONG_HASH=$(sha256sum "$T/long.mp4" | cut -c1-16)
python3 playout/prep.py --config "$T/p6/config.yaml" add "$T/m.mp4" --id e1 > /dev/null
python3 playout/prep.py --config "$T/p6/config.yaml" add "$T/long.mp4" --id e1 --force > /dev/null
check "$(grep -c 'duration_s: 9' "$T/p6/catalog.yaml")" 1 "--force refreshed the catalog duration"
python3 playout/prep.py --config "$T/p6/config.yaml" add "$T/silent.mp4" > "$T/o" 2>&1; check "$?" 2 "silent master refused"
check "$(grep -c 'has no audio track' "$T/o")" 1 "with a plain reason"
python3 playout/prep.py --config "$T/p6/config.yaml" add "$T/long.mp4" --id cut --cut 2 6 > /dev/null
check "$(ffprobe -v error -show_entries stream=duration -of csv=p=0 "$T/p6/library/cut.mp4" | awk '{printf "%d ", $1 + 0.5}')" "5 5 " "--cut 2 6 leaves 5 s of picture and 5 s of sound"
check "$(ls "$T/p6/library" | grep -c partial)" 0 "no partial files left"
check "$(sha256sum "$T/long.mp4" | cut -c1-16)" "$LONG_HASH" "master file is byte-for-byte unchanged after three uses"

echo "P7 (new) a damaged library file and very long accented titles, 100 s engine run"
cp -r "$DEMO" "$T/station"; rm -f "$T/station/state/"* "$T/station/out/"*
head -c 4000 /dev/urandom > "$T/station/library/demo-episode-3.mp4"
python3 - "$T/station/catalog.yaml" <<'EOF'
import sys, yaml
path = sys.argv[1]; entries = yaml.safe_load(open(path))
for entry in entries:
    entry["weight"] = 1000.0 if entry["id"] == "demo-episode-3" else 1.0   # picked first
    entry["title"] = "Caf\u00e9 M\u00e9moire \u2013 a very long episode title that runs well past the edge of any screen " + entry["title"]
yaml.safe_dump(entries, open(path, "w"), sort_keys=False, allow_unicode=True)
EOF
printf "cooldown_hours: 0.02\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$T/station/config.yaml"
docker rm -f playout-probe >/dev/null 2>&1
timeout 100 docker run --rm --name playout-probe --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$ROOT":/playout:ro -v "$T/station":/station \
  -e PLAYOUT_STATION=/station -e OVERLAY=1 -e PLAYOUT_TEST_FILE=/station/out/test.flv playout > "$T/station/out/engine.log" 2>&1
docker rm -f playout-probe >/dev/null 2>&1
eval "$(python3 scripts/dev/station_facts.py "$T/station" "$T/station/out/engine.log")"
LENGTH=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$T/station/out/test.flv" | cut -d. -f1)
atleast "${LENGTH:-0}" 88 "stream kept going despite the damaged file, seconds"
check "$(ffmpeg -v error -i "$T/station/out/test.flv" -f null - 2>&1 | wc -l)" 0 "no decode errors in the output"
check "$(ffprobe -v error -select_streams v -show_entries packet=pts_time -of csv=p=0 "$T/station/out/test.flv" | awk 'NR>1 && $1-p>0.1 {n++} {p=$1} END {print n+0}')" 0 "no gaps in the output"
atleast "$aired" 4 "healthy episodes still aired"
atleast "$(grep -c 'scheduler: annotate.*demo-episode-3' "$T/station/out/engine.log")" 1 "the damaged file was picked"
echo "   INFO  damaged file picked: $(grep -c 'scheduler: annotate.*demo-episode-3' "$T/station/out/engine.log") time(s); standby used $standby_switches time(s)"
sched --config "$T/station/config.yaml" report --hours 1 | tee "$T/o"
atleast "$(grep -oE '[0-9]+ picked with no on-air report' "$T/o" | cut -d' ' -f1)" 1 "report shows the pick that never played"
ffmpeg -v error -y -ss 30 -i "$T/station/out/test.flv" -frames:v 1 -vf scale=960:-1 "$OUT/frame_longtitle.png"
grep -m1 "scheduler: annotate" "$T/station/out/engine.log" | cut -c1-190

echo "P8 (was the key check) stream key in the resilience engine log"
if [ -f "$OUT/engine.log" ]; then check "$(grep -c 'live/demo' "$OUT/engine.log")" 0 "key does not appear"; else echo "   SKIP  no resilience log present"; fi

rm -rf "$T"
[ "$FAILED" = 0 ] && echo "PROBES: ALL PASS" || echo "PROBES: FAILURES ABOVE"
exit "$FAILED"

#!/bin/bash
# Live proof of the real start-up path and the real watchdog loop (nothing leaves this machine):
#   1. Build a station exactly as the README says (example config, prep add, prep standby, check).
#   2. Start it with scripts/run.sh, streaming over Docker's normal network to a local receiver.
#   3. Run the watchdog as a real loop with a local webhook receiver, then:
#      stop the engine, freeze the engine, delete the engine, break the catalog.
#      Then the start-up refusals and an engine that crashes in a loop.
# Takes about 14 minutes. Exit code 0 only if every check passes.
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"; T=$(mktemp -d); ST="$T/station"; ALERTS="$T/alerts.txt"; : > "$ALERTS"
FAILED=0
check() { if [ "$1" = "$2" ]; then echo "   PASS  $3"; else echo "   FAIL  $3 (got $1, wanted $2)"; FAILED=1; fi; }
atleast() { if [ "$1" -ge "$2" ]; then echo "   PASS  $3 ($1)"; else echo "   FAIL  $3 (got $1, wanted at least $2)"; FAILED=1; fi; }
alerts() { grep -c "$1" "$ALERTS"; }
waitfor() {   # waitfor SECONDS COMMAND...: poll until the command succeeds
  local limit=$1; shift
  for _ in $(seq 1 "$limit"); do if "$@" >/dev/null 2>&1; then return 0; fi; sleep 1; done; return 1
}
running() { [ "$(docker inspect -f '{{.State.Running}} {{.State.Paused}}' playout 2>/dev/null)" = "true false" ]; }
cleanup() {
  [ -n "${WATCH:-}" ] && kill "$WATCH" 2>/dev/null
  [ -n "${HOOK:-}" ] && kill "$HOOK" 2>/dev/null
  [ -n "${LISTEN:-}" ] && kill "$LISTEN" 2>/dev/null; pkill -f "listen 1 -i rtmp://0.0.0.0:19352" 2>/dev/null
  [ -n "${WATCH2:-}" ] && kill "$WATCH2" 2>/dev/null
  docker rm -f playout playout-crashloop >/dev/null 2>&1
  rm -rf "$T"
}
trap cleanup EXIT
if docker container inspect playout >/dev/null 2>&1; then echo "a container named 'playout' already exists; not touching it" >&2; trap - EXIT; rm -rf "$T"; exit 1; fi
docker image inspect playout >/dev/null 2>&1 || docker build -q -t playout . >/dev/null

echo "1. build a station the way the README says"
mkdir -p "$ST" "$T/masters"
cp config.example.yaml "$ST/config.yaml"
# The example window is 96 hours; this test library is 100 seconds, so use a 36-second window.
sed -i 's/^cooldown_hours: 96 /cooldown_hours: 0.01 /' "$ST/config.yaml"
for n in 1 2 3 4 5; do
  ffmpeg -v error -y -f lavfi -i "testsrc2=size=1280x720:rate=25" -f lavfi -i "sine=frequency=$((300 + 100 * n))" \
    -t 20 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$T/masters/Episode $n.mp4"
  python3 playout/prep.py --config "$ST/config.yaml" add "$T/masters/Episode $n.mp4" --title "Episode $n" >/dev/null
done
ffmpeg -v error -y -f lavfi -i "color=c=gray:size=1280x720:rate=30" -f lavfi -i "sine=frequency=150" -t 6 \
  -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$T/masters/standby.mp4"
python3 playout/prep.py --config "$ST/config.yaml" standby "$T/masters/standby.mp4" >/dev/null
python3 playout/scheduler.py --config "$ST/config.yaml" check > "$T/check.txt" 2>&1; check "$?" 0 "station check passes"
check "$(grep -c '5 playable episodes' "$T/check.txt")" 1 "check counts the 5 episodes"

echo "2. start it with scripts/run.sh over Docker's normal network"
GATEWAY=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')
( n=0; while true; do n=$((n + 1)); ffmpeg -v error -listen 1 -i "rtmp://0.0.0.0:19352/live/demo" -c copy -y "$T/rx$n.flv" >/dev/null 2>&1; sleep 0.3; done ) &
LISTEN=$!
printf "STREAM_URL=rtmp://%s:19352/live\nSTREAM_KEY=demo\nOVERLAY=1\nVIDEO_KBPS=6000\n" "$GATEWAY" > "$ST/.env"; chmod 600 "$ST/.env"
bash scripts/run.sh "$ST" > "$T/run.txt" 2>&1; check "$?" 0 "run.sh starts the engine"
check "$(grep -c 'note:' "$T/run.txt")" 0 "no warning about the .env file"
check "$(docker inspect -f '{{.HostConfig.NetworkMode}}' playout)" "bridge" "engine is on Docker's normal network, not the host's"
check "$(docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' playout)" "unless-stopped" "engine restarts by itself after a crash or reboot"
check "$(docker inspect -f '{{.Config.User}}' playout)" "$(id -u):$(id -g)" "engine does not run as root"
check "$(docker inspect -f '{{.HostConfig.CapDrop}}' playout)" "[ALL]" "engine holds no extra system privileges"
check "$(docker inspect -f '{{.HostConfig.LogConfig.Type}} {{index .HostConfig.LogConfig.Config "max-size"}}' playout)" "json-file 10m" "engine log cannot grow without limit"
sleep 45
SIZE=$(stat -c %s "$T/rx1.flv" 2>/dev/null || echo 0)
atleast "$SIZE" 5000000 "local receiver is getting the stream, bytes"
eval "$(python3 scripts/dev/station_facts.py "$ST")"
atleast "$aired" 2 "episodes reported on air"
check "$(docker logs playout 2>&1 | grep -c 'live/demo')" 0 "stream key does not appear in the engine log"

echo "3. watchdog as a real loop"
python3 scripts/dev/hook_server.py 19353 "$ALERTS" & HOOK=$!
sleep 1
ENGINE_CONTAINER=playout ALERT_WEBHOOK=http://127.0.0.1:19353/hook WATCH_INTERVAL_S=3 STALL_GRACE_S=15 \
  REPORT_HOUR=$(date +%-H) python3 playout/watchdog.py --config "$ST/config.yaml" > "$T/watchdog.log" 2>&1 & WATCH=$!
sleep 8
check "$(alerts 'Playout daily report - last 24 h')" 1 "daily report delivered to the webhook"

echo "   a. engine stopped"
docker stop -t 3 playout >/dev/null
waitfor 20 running; check "$?" 0 "watchdog started it again"
check "$(alerts 'DOWN')" 0 "one short blip raises no alarm"
sleep 20

echo "   b. engine frozen (still 'running', but doing nothing)"
docker pause playout >/dev/null
STARTED=$(docker inspect -f '{{.State.StartedAt}}' playout)
restarted() { [ "$(docker inspect -f '{{.State.StartedAt}}' playout)" != "$STARTED" ] && running; }
waitfor 90 restarted; check "$?" 0 "watchdog noticed the hang and restarted the engine"
sleep 20

echo "   c. engine deleted (the watchdog cannot fix this alone)"
docker rm -f playout >/dev/null
has_down() { [ "$(alerts 'Playout stream is DOWN')" -ge 1 ]; }
waitfor 40 has_down; check "$?" 0 "DOWN alert delivered after repeated failures"
bash scripts/run.sh "$ST" > "$T/run2.txt" 2>&1; check "$?" 0 "run.sh brings it back"
has_recovered() { [ "$(alerts 'recovered after')" -ge 1 ]; }
waitfor 40 has_recovered; check "$?" 0 "recovery announced"
sleep 15

echo "   d. catalog broken, then fixed"
cp "$ST/catalog.yaml" "$T/catalog.keep"
printf -- "- id: e1\n  file: [unclosed\n" > "$ST/catalog.yaml"
has_problem() { [ "$(alerts 'Playout config problem: invalid YAML')" -ge 1 ]; }
waitfor 20 has_problem; check "$?" 0 "config problem reported with the real cause"
BEFORE=$(docker inspect -f '{{.State.StartedAt}}' playout)
sleep 25
check "$(docker inspect -f '{{.State.StartedAt}}' playout)" "$BEFORE" "engine was not restarted over a typo"
echo "      ... and the engine freezes while the typo is still there"
docker pause playout >/dev/null
STARTED=$(docker inspect -f '{{.State.StartedAt}}' playout)
waitfor 90 restarted; check "$?" 0 "the hang is still noticed and the engine restarted"
sleep 20
eval "$(python3 scripts/dev/station_facts.py "$ST")"; AIRED_DURING=$aired
cp "$T/catalog.keep" "$ST/catalog.yaml"
has_fixed() { [ "$(alerts 'config problem is fixed')" -ge 1 ]; }
waitfor 20 has_fixed; check "$?" 0 "fix announced"
sleep 25
eval "$(python3 scripts/dev/station_facts.py "$ST")"
atleast "$aired" $((AIRED_DURING + 1)) "episodes still airing at the end"
echo "   e. run.sh refuses what cannot work, and leaves the running engine alone"
BEFORE=$(docker inspect -f '{{.State.StartedAt}}' playout)
cp -r "$ST" "$T/station2"
printf "STREAM_URL=rtmp://%s:19352/live\nSTREAM_KEY=\n" "$GATEWAY" > "$T/station2/.env"; chmod 600 "$T/station2/.env"
bash scripts/run.sh "$T/station2" > "$T/run3.txt" 2>&1; check "$?" 1 "empty stream key refused"
check "$(grep -c 'STREAM_KEY is empty or missing' "$T/run3.txt")" 1 "and the reason is named"
cp "$ST/.env" "$T/station2/.env"
bash scripts/run.sh "$T/station2" > "$T/run4.txt" 2>&1; check "$?" 1 "a second station under the same container name is refused"
check "$(grep -c 'already exists for another station' "$T/run4.txt")" 1 "and the reason is named"
sed -i 's/^  library_root: .*/  library_root: \/somewhere\/else/' "$T/station2/config.yaml"
bash scripts/run.sh "$T/station2" --replace > "$T/run5.txt" 2>&1; check "$?" 1 "a library outside the station folder is refused"
check "$(grep -c 'must be relative to the station folder' "$T/run5.txt")" 1 "and the reason is named"
cp "$ST/config.yaml" "$T/station2/config.yaml"; chmod 000 "$T/station2"/library/*.mp4
bash scripts/run.sh "$T/station2" --replace > "$T/run7.txt" 2>&1; check "$?" 1 "a station whose files may not be opened is refused"
check "$(grep -c "not readable by this user" "$T/run7.txt")" 1 "and the reason is named"
chmod 644 "$T/station2"/library/*.mp4
for f in "$T/station2"/library/*.mp4; do head -c 100000 /dev/urandom > "$f"; done
bash scripts/run.sh "$T/station2" --replace > "$T/run8.txt" 2>&1; check "$?" 1 "a station whose files are all damaged is refused"
check "$(grep -c "cannot read a single library file" "$T/run8.txt")" 1 "and the reason is named"
check "$(grep -c "cannot be read as a media file" "$T/run8.txt")" 5 "with every file listed"
check "$(docker inspect -f '{{.State.StartedAt}}' playout)" "$BEFORE" "the engine on air was not touched by any of it"
check "$(docker inspect -f '{{index .Config.Labels "playout.station"}}' playout)" "$ST" "and still belongs to the first station"

echo "   f. an engine that crashes at once, again and again (Docker keeps restarting it)"
docker rm -f playout-crashloop >/dev/null 2>&1
docker run -d --name playout-crashloop --restart always --entrypoint sh playout -c "exit 1" >/dev/null
ENGINE_CONTAINER=playout-crashloop ALERT_WEBHOOK=http://127.0.0.1:19353/hook WATCH_INTERVAL_S=3 STALL_GRACE_S=15 \
  REPORT_HOUR=$(( ($(date +%-H) + 12) % 24 )) python3 playout/watchdog.py --config "$ST/config.yaml" > "$T/watchdog2.log" 2>&1 & WATCH2=$!
COUNT_BEFORE=$(alerts 'DOWN\|restarts in the last hour')
more_alerts() { [ "$(alerts 'DOWN\|restarts in the last hour')" -gt "$COUNT_BEFORE" ]; }
waitfor 60 more_alerts; check "$?" 0 "the crash loop is reported"
kill "$WATCH2" 2>/dev/null; docker rm -f playout-crashloop >/dev/null 2>&1
check "$(grep -c Traceback "$T/watchdog2.log")" 0 "second watchdog log has no crash"
# Judged here, before the steps that make every file unplayable: with nothing playable the scheduler
# is down to fallback picks, and the report counts failed picks as if they had aired.
python3 playout/scheduler.py --config "$ST/config.yaml" report --hours 1 > "$T/report.txt"
check "$?" 0 "no repeats inside the window through stops, freezes, restarts and typos"
echo "   g. one library file damaged: run.sh warns and still starts the stream"
head -c 200000 /dev/urandom > "$ST/library/episode-5.mp4"
bash scripts/run.sh "$ST" > "$T/run6.txt" 2>&1; check "$?" 0 "run.sh starts the engine despite one unreadable file"
check "$(grep -c "episode-5.mp4 cannot be read as a media file" "$T/run6.txt")" 1 "the file is named"
check "$(grep -c "WARNING" "$T/run6.txt")" 1 "as a warning"
check "$(docker ps -a --format "{{.Names}}" | grep -c "^playout-next$")" 0 "no half-made engine is left behind"
waitfor 20 running; check "$?" 0 "the engine is running"
eval "$(python3 scripts/dev/station_facts.py "$ST")"; AIRED_BEFORE=$aired
sleep 45
eval "$(python3 scripts/dev/station_facts.py "$ST")"
atleast "$aired" $((AIRED_BEFORE + 1)) "and episodes air"
echo "   h. every library file becomes unreadable while the stream runs"
chmod 000 "$ST"/library/*.mp4
has_locked() { [ "$(alerts 'config problem: none of the 5 enabled episodes has its file')" -ge 1 ]; }
waitfor 60 has_locked; check "$?" 0 "the watchdog reports that no file can be opened"
chmod 644 "$ST"/library/*.mp4
has_unlocked() { [ "$(alerts 'config problem is fixed')" -ge 2 ]; }
waitfor 60 has_unlocked; check "$?" 0 "and reports when they can again"
echo "   i. every library file is damaged while the stream runs (readable, but not playable)"
for f in "$ST"/library/*.mp4; do cp "$f" "$T/keep-$(basename "$f")"; head -c 100000 /dev/urandom > "$f"; done
has_stall() { [ "$(alerts 'none has gone on air')" -ge 1 ]; }
waitfor 240 has_stall; check "$?" 0 "the watchdog reports that nothing is getting on air"
for f in "$ST"/library/*.mp4; do cp "$T/keep-$(basename "$f")" "$f"; done
has_air() { [ "$(alerts 'going on air again')" -ge 1 ]; }
waitfor 240 has_air; check "$?" 0 "and reports when episodes air again"
check "$(grep -c Traceback "$T/watchdog.log")" 0 "watchdog log has no crash"
check "$(kill -0 "$WATCH" 2>/dev/null && echo alive)" "alive" "watchdog is still running"
python3 playout/scheduler.py --config "$ST/config.yaml" report --hours 1
echo "--- alerts received"; cut -c1-150 "$ALERTS"
[ "$FAILED" = 0 ] && echo "LIVE RUN: ALL PASS" || { echo "LIVE RUN: FAILURES ABOVE"; tail -15 "$T/watchdog.log" | cut -c1-200; }
exit "$FAILED"

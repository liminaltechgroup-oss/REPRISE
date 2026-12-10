#!/bin/bash
# Probe: one unreadable or damaged history.db crashes the watchdog. check_station turns the
# SQLite error into a config problem and alerts, then heartbeat() raises the same error uncaught.
# Under the systemd example (Restart=always, RestartSec=10) the watchdog restarts with fresh state
# and sends the same alert again: one alert per restart, about six a minute, and no hang checks.
# Uses no container (ENGINE_CONTAINER names one that does not exist). Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/library" "$T/media" "$T/state"; : > "$T/media/standby.mp4"; : > "$T/library/e1.mp4"
printf "cooldown_hours: 1\npaths:\n  library_root: library\n" > "$T/config.yaml"
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 60\n" > "$T/catalog.yaml"
head -c 4096 /dev/urandom > "$T/state/history.db"          # a damaged database file
for run in 1 2 3; do
  ENGINE_CONTAINER=no-such-container-review python3 "$ROOT/playout/watchdog.py" --config "$T/config.yaml" --once > "$T/out" 2>&1
  echo "watchdog run $run: exit $?, alerts $(grep -c 'ALERT' "$T/out"), traceback $(grep -c Traceback "$T/out"), last line: $(tail -1 "$T/out")"
done

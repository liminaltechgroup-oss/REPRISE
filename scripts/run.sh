#!/bin/bash
# Start (or restart) the playout engine for a station.
# Usage: scripts/run.sh /path/to/station [--replace]
#   --replace   allow replacing an engine container that is running a DIFFERENT station
# The container is named "playout" unless ENGINE_CONTAINER is set (use the same name for the watchdog).
set -euo pipefail
STATION="$(cd "${1:?usage: run.sh /path/to/station [--replace]}" && pwd)"
REPLACE="${2:-}"
CODE="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${ENGINE_CONTAINER:-playout}"
for needed in config.yaml catalog.yaml .env media/standby.mp4; do
  [ -f "$STATION/$needed" ] || { echo "missing: $STATION/$needed" >&2; exit 1; }
done
if grep -q "paste-your-stream-key-here" "$STATION/.env"; then
  echo "set STREAM_KEY in $STATION/.env first" >&2; exit 1
fi
# Docker passes .env values through exactly as written, so quotes would become part of the key.
if grep -qE "^[A-Za-z_]+=[\"']" "$STATION/.env"; then
  echo "remove the quotes around values in $STATION/.env (write STREAM_KEY=abc, not STREAM_KEY=\"abc\")" >&2; exit 1
fi
# An empty address or key would start an engine that exits at once, over and over.
setting() { grep -E "^$1=" "$STATION/.env" | tail -1 | cut -d= -f2- | tr -d '[:space:]'; }
for needed in STREAM_URL STREAM_KEY; do
  [ -n "$(setting "$needed")" ] || { echo "$needed is empty or missing in $STATION/.env" >&2; exit 1; }
done
if [ "$(stat -c %a "$STATION/.env" 2>/dev/null | cut -c2-)" != "00" ]; then
  echo "note: $STATION/.env holds your stream key and other users on this machine can read it; run: chmod 600 $STATION/.env" >&2
fi
# Refuse to go live unless the config and catalog load and at least one episode can play.
python3 "$CODE/playout/scheduler.py" --config "$STATION/config.yaml" check || exit 1
mkdir -p "$STATION/state"
docker image inspect playout >/dev/null 2>&1 || docker build -t playout "$CODE"
# The same check again from INSIDE the engine's container, which sees only the station folder.
# This catches anything the engine cannot reach (another disk, a link leading outside, permissions).
# The engine runs as you, with your groups, so it can open what you can open.
# The start-up checks below run with exactly these rights too, so they see what the engine will see:
# also when root starts this script (the engine drops root's special rights; so must the checks).
RIGHTS=(--user "$(id -u):$(id -g)" --cap-drop ALL --security-opt no-new-privileges)
for group in $(id -G); do RIGHTS+=(--group-add "$group"); done
RIGHTS+=(--pids-limit 512)
inside() {
  docker run --rm "${RIGHTS[@]}" -e HOME=/tmp -v "$CODE":/playout:ro -v "$STATION":/station \
    --entrypoint python3 playout /playout/playout/scheduler.py --config /station/config.yaml "$@"
}
if ! inside check | sed 's/^ok:/as the engine sees it:/'; then
  echo "the engine's container cannot use this station (reason above); the stream was not started" >&2; exit 1
fi
# Can the engine READ the files, and do their lengths match the catalog? If it can read none of them,
# the stream would show only the standby clip: refuse. If some are bad, warn and start: the engine skips
# a file it cannot read, and one bad file must not keep the whole stream off the air.
LENGTHS=0; inside check --durations >/dev/null || LENGTHS=$?
if [ "$LENGTHS" = 4 ]; then
  echo "the engine cannot read a single library file (see above; often the files belong to another user);" >&2
  echo "the stream was not started" >&2; exit 1
elif [ "$LENGTHS" != 0 ]; then
  echo "WARNING: the files listed above are unreadable or their length differs from the catalog." >&2
  echo "The stream is started anyway. An unreadable file never airs; a wrong length makes the watchdog" >&2
  echo "misjudge that episode. Fix them soon." >&2
fi
# Never silently replace an engine that is on air for another station.
if docker container inspect "$NAME" >/dev/null 2>&1; then
  ON_AIR=$(docker container inspect -f '{{index .Config.Labels "playout.station"}}' "$NAME" 2>/dev/null || true)
  if [ "$ON_AIR" != "$STATION" ] && [ "$REPLACE" != "--replace" ]; then
    echo "a container named $NAME already exists for another station (${ON_AIR:-unknown})." >&2
    echo "stop it first, set ENGINE_CONTAINER to another name, or pass --replace" >&2; exit 1
  fi
fi
# Create the new engine BEFORE removing the one on air: if it cannot be created, the old one keeps running.
# The log driver is named because the size limits below exist only for this driver.
if docker container inspect "$NAME-next" >/dev/null 2>&1; then
  LEFT=$(docker container inspect -f '{{index .Config.Labels "playout.station"}} {{.State.Running}}' "$NAME-next" 2>/dev/null || true)
  if [ "$LEFT" != "$STATION false" ]; then
    echo "a container named $NAME-next exists and is not a leftover of this station ($LEFT)." >&2
    echo "this script needs that name for a moment; remove or rename that container, or set ENGINE_CONTAINER" >&2; exit 1
  fi
  docker rm "$NAME-next" >/dev/null
fi
if ! docker create --name "$NAME-next" --label "playout.station=$STATION" --restart unless-stopped \
    "${RIGHTS[@]}" \
    --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 \
    -e HOME=/tmp --env-file "$STATION/.env" \
    -e PLAYOUT_STATION=/station -v "$CODE":/playout:ro -v "$STATION":/station playout >/dev/null; then
  echo "the new engine could not be created (reason above); nothing was changed" >&2; exit 1
fi
docker rm -f "$NAME" >/dev/null 2>&1 || true
docker rename "$NAME-next" "$NAME"
docker start "$NAME" >/dev/null
echo "engine started as '$NAME'. Logs: docker logs -f $NAME"

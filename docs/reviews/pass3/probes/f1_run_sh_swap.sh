#!/bin/bash
# Probe (S5 fix): run.sh now creates "$NAME-next", removes "$NAME", renames and starts.
#  1) A create that fails (a malformed line in .env): is the engine on air left alone?
#  2) Another station's engine whose name happens to be "$NAME-next" (ENGINE_CONTAINER=playout-review
#     for this station, playout-review-next for the other): run.sh removes it without a word,
#     although R12's rule is "never silently replace an engine that is on air for another station".
#  3) Two run.sh for the same station at the same moment (for example a double click, or a timer
#     and a person): what is left?
# Uses copies of demo/ (run scripts/dev/make_demo.sh first) and the containers playout-review and
# playout-review-next, both removed at the end. Run from the repo root: bash docs/reviews/pass3/probes/f1_run_sh_swap.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
[ -d "$ROOT/demo/library" ] || { echo "run scripts/dev/make_demo.sh first"; exit 1; }
T=$(mktemp -d)
cleanup() { docker rm -f playout-review playout-review-next >/dev/null 2>&1; rm -rf "$T"; }
trap cleanup EXIT
make_station() {
  cp -r "$ROOT/demo" "$1"; rm -rf "$1/state/"* "$1/out/"* 2>/dev/null
  printf "STREAM_URL=rtmp://127.0.0.1:1/live\nSTREAM_KEY=probe-key\nPLAYOUT_TEST_FILE=/station/out/stream.ts\n" > "$1/.env"
  chmod 600 "$1/.env"
}
state() { for c in playout-review playout-review-next; do
  printf '%s=%s ' "$c" "$(docker container inspect -f '{{.State.Status}}/{{index .Config.Labels "playout.station"}}' $c 2>/dev/null | sed "s#$T#<tmp>#g" || echo absent)"; done; echo; }
make_station "$T/a"; make_station "$T/other"
run() { ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$@" 2>&1 | sed "s#$T#<tmp>#g" | tail -2 | tr '\n' ' '; echo "(exit ${PIPESTATUS[0]})"; }

echo "== 1) failed create"
echo "  first start: $(run "$T/a")"
ID_BEFORE=$(docker container inspect -f '{{.Id}}' playout-review | cut -c1-12)
cp "$T/a/.env" "$T/a/.env.good"; printf "BAD NAME=1\n" >> "$T/a/.env"
echo "  start with a malformed .env: $(run "$T/a")"
echo "  engine on air afterwards: $(docker container inspect -f '{{.Id}} {{.State.Status}}' playout-review | cut -c1-12) $(docker container inspect -f '{{.State.Status}}' playout-review) (before: $ID_BEFORE)"
echo "  state: $(state)"
cp "$T/a/.env.good" "$T/a/.env"; docker rm -f playout-review >/dev/null

echo "== 2) another station's engine named playout-review-next"
docker run -d --name playout-review-next --label "playout.station=$T/other" --env-file "$T/other/.env" \
  -v "$ROOT":/playout:ro -v "$T/other":/station --user "$(id -u):$(id -g)" -e HOME=/tmp playout >/dev/null
sleep 3
echo "  before: $(state)"
echo "  run.sh for station a: $(run "$T/a")"
echo "  after:  $(state)"
docker rm -f playout-review >/dev/null 2>&1

echo "== 3) two run.sh at once, same station (5 tries)"
for try in 1 2 3 4 5; do
  docker rm -f playout-review playout-review-next >/dev/null 2>&1
  ( run "$T/a" > "$T/r1" ) & ( run "$T/a" > "$T/r2" ) & wait
  echo "  try $try: first $(cat "$T/r1")"
  echo "         second $(cat "$T/r2")"
  echo "         left: $(state)"
done

#!/bin/bash
# Probe X4 (V4 re-check): does run.sh's own start-up check, as root, see the library as the engine does?
# docs/reviews/pass5/probes/v4_root_check_vs_engine_caps.sh writes the docker flags out by hand, so it cannot
# tell whether run.sh changed. This probe takes the RIGHTS lines and inside() verbatim from
# scripts/run.sh and runs them twice: with `id` answering as root (uid 0, gid 0, groups 0), which is
# what `sudo bash scripts/run.sh` gives, and as this user. Then it runs the engine's own flag list
# (the same RIGHTS array, as docker create receives it) on the same file.
# Station: a copy of demo/ (config, catalog, library) in docs/reviews/pass6/scratch; one library file is made
# 640 and owned by 12345:12345. Needs the image "playout"; uses no container name; removes what it made.
# Run from the repo root: bash docs/reviews/pass6/probes/x4_run_sh_rights_as_root.sh
set -u
ROOT="$(pwd)"
CODE="$ROOT"
T="$ROOT/docs/reviews/pass6/scratch/x4.$$"
STATION="$T/station"
mkdir -p "$STATION/state" "$STATION/library" "$STATION/media" || exit 1
cp demo/config.yaml demo/catalog.yaml "$STATION/"
cp demo/media/standby.mp4 "$STATION/media/"
cp demo/library/*.mp4 "$STATION/library/"
chmod 777 "$STATION/state"            # so the history question does not hide the library question (case A)
cleanup() {
  docker run --rm --user 0 --entrypoint sh -v "$T":/t playout -c "chown -R $(id -u):$(id -g) /t" >/dev/null 2>&1
  rm -rf "$T"
}
trap cleanup EXIT
docker run --rm --user 0 --entrypoint sh -v "$STATION/library":/l playout \
  -c "chown 12345:12345 /l/demo-episode-3.mp4; chmod 640 /l/demo-episode-3.mp4" >/dev/null
ls -ln "$STATION/library/demo-episode-3.mp4" | awk '{print "file:", $1, $3":"$4, $9}'
BLOCK="$(sed -n '/^RIGHTS=(/,/^}/p' scripts/run.sh)"
echo "--- taken from scripts/run.sh:"; echo "$BLOCK"; echo "---"

as_root() {
  id() { case "${1:-}" in -u|-g|-G) echo 0 ;; *) command id "$@" ;; esac; }
  eval "$BLOCK"
  echo "RIGHTS as root: ${RIGHTS[*]}"
  echo -n "case A, root: inside check: "; inside check 2>&1 | tail -1
  echo -n "case A, root: inside check --durations exit "; inside check --durations >/dev/null 2>"$T/err"; echo "$? ; $(grep -c 'demo-episode-3' "$T/err") line(s) name demo-episode-3: $(grep -m1 'demo-episode-3' "$T/err")"
  echo -n "case A, root: the engine's flags, open(): "
  docker run --rm "${RIGHTS[@]}" -v "$STATION":/station --entrypoint python3 playout \
    -c 'open("/station/library/demo-episode-3.mp4","rb").read(1); print("opens")' 2>&1 | tail -1
  chmod 755 "$STATION/state"
  echo -n "case B, root, state folder of this user (755): inside check: "; inside check 2>&1 | tail -1
  chmod 777 "$STATION/state"
  unset -f id
  # The root run left a root-owned history behind; remove it so the user case starts clean.
  docker run --rm --user 0 --entrypoint sh -v "$STATION/state":/s playout -c 'rm -f /s/*' >/dev/null
}
as_user() {
  eval "$BLOCK"
  echo "RIGHTS as this user: ${RIGHTS[*]}"
  echo -n "case A, user: inside check --durations exit "; inside check --durations >/dev/null 2>"$T/err"; echo "$? ; stderr: $(tr "\n" " " < "$T/err")"
}
( as_root )
( as_user )

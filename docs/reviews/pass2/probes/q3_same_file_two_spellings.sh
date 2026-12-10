#!/bin/bash
# Probe (R6 follow-up): the duplicate-file check and the new file-keyed cooldown compare the file
# name exactly as typed. "e1.mp4" and "./e1.mp4" (or "sub/../e1.mp4", or a link inside the library)
# are one file under two spellings: 'check' passes, both ids air inside the window, and the report,
# which also keys on the typed name, counts no repeat. README: "The same file under a new id is the
# same episode."
# Three-episode library, 96 h window, topic_gap 0. Real CLI. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/library" "$T/media"; : > "$T/media/standby.mp4"
for n in 1 2 3; do : > "$T/library/e$n.mp4"; done
printf "cooldown_hours: 96\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$T/config.yaml"
cat > "$T/catalog.yaml" <<'YAML'
- id: e1
  file: e1.mp4
  duration_s: 3600
- id: e1-encore
  file: ./e1.mp4
  duration_s: 3600
- id: e2
  file: e2.mp4
  duration_s: 3600
- id: e3
  file: e3.mp4
  duration_s: 3600
YAML
sched() { python3 "$ROOT/playout/scheduler.py" --config "$T/config.yaml" "$@"; }
sched check; echo "check exit $?"
seen=""
for n in 1 2 3 4; do
  P=$(sched next 2>/dev/null)
  id=$(printf '%s' "$P" | sed -n 's/.*episode_id="\([^"]*\)".*/\1/p')
  file=$(readlink -f "${P##*:}")
  echo "pick $n: id $id -> $(basename "$file")"
  sched aired "$id"
  seen="$seen $(basename "$file")"
done
echo "real files aired in 4 picks:$seen"
echo "times library/e1.mp4 aired: $(printf '%s\n' $seen | grep -c '^e1.mp4$') (all inside one 96 h window)"
sched report --hours 24; echo "report exit $?"

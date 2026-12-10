#!/bin/bash
# Probe: the cooldown is keyed on the episode id, not the file. Renaming an id in catalog.yaml
# (a hand edit the README invites) lets the same file air again at once as a "normal" pick,
# and the report counts no repeat. Two-episode library so the outcome does not depend on the draw.
# Run from the repo root: bash docs/reviews/probes/p2_id_rename.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/library" "$T/media"; : > "$T/media/standby.mp4"
for n in 1 2; do : > "$T/library/e$n.mp4"; done
printf "cooldown_hours: 96\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$T/config.yaml"
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 3600\n- id: e2\n  file: e2.mp4\n  duration_s: 3600\n" > "$T/catalog.yaml"
sched() { python3 "$ROOT/playout/scheduler.py" --config "$T/config.yaml" "$@"; }
for n in 1 2; do P=$(sched next --plain 2>/dev/null); echo "pick $n: $(basename "$P")"; sched aired "$(basename "$P" .mp4)"; done
sed -i "s/^- id: e1\$/- id: e1-renamed/" "$T/catalog.yaml"
echo "catalog edit: id e1 renamed to e1-renamed (file e1.mp4 unchanged)"
P=$(sched next --plain 2> "$T/err"); echo "pick 3: $(basename "$P")  scheduler note: $(cat "$T/err")"
sched aired e1-renamed
sched history -n 5
sched report --hours 24; echo "report exit code: $?"

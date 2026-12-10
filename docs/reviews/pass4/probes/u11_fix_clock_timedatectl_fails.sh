#!/bin/bash
# Probe (3i): fix-clock --apply when timedatectl EXISTS but cannot answer (as when systemd-timedated or the
# system bus is unavailable: it exits 1 with "Failed to connect to bus"). One history entry 30 days ahead.
# Host only. Temporary files under docs/reviews/pass4/scratch/. Run from the repo root:
#   bash docs/reviews/pass4/probes/u11_fix_clock_timedatectl_fails.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/station/state"
printf '#!/bin/sh\necho "Failed to connect to bus: No such file or directory" >&2\nexit 1\n' > "$T/bin/timedatectl"; chmod +x "$T/bin/timedatectl"
printf "cooldown_hours: 24\n" > "$T/station/config.yaml"
python3 - "$T/station/state/history.db" "$ROOT" <<'PY'
import sys, time
sys.path.insert(0, sys.argv[2])
from playout import scheduler as s
h = s.History(sys.argv[1]); ahead = time.time() + 30 * 86400
h.record(s.Pick(s.Episode(id="e1", title="t", file="e1.mp4", duration_s=600), 1, "normal"), started_at=ahead, picked_at=ahead); h.close()
PY
PATH="$T/bin:$PATH" timedatectl show -p NTPSynchronized --value; echo "timedatectl exit $?"
PATH="$T/bin:$PATH" python3 "$ROOT/playout/scheduler.py" --config "$T/station/config.yaml" fix-clock --apply > "$T/o" 2>&1
echo "fix-clock --apply: exit $?"; sed "s#$T#<tmp>#g" "$T/o" | sed 's/^/    /'

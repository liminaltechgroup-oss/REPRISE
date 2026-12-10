#!/bin/bash
# Probe (S2 fix): fix-clock on a machine whose timedatectl says the clock is NOT synchronized, and
# with --clock-is-right. A fake timedatectl on PATH answers "no". The history has one entry dated
# a day after the real clock (as after a spell of running ahead).
# Run from the repo root: bash docs/reviews/pass3/probes/c2_fix_clock_unsynchronized.sh
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin" "$T/s/library" "$T/s/media" "$T/s/state"
printf '#!/bin/sh\necho no\n' > "$T/bin/timedatectl"; chmod +x "$T/bin/timedatectl"
: > "$T/s/media/standby.mp4"; : > "$T/s/library/e1.mp4"
printf "cooldown_hours: 24\npaths:\n  library_root: library\n" > "$T/s/config.yaml"
printf -- "- id: e1\n  file: e1.mp4\n  duration_s: 3600\n" > "$T/s/catalog.yaml"
python3 - "$T/s/state/history.db" "$ROOT" <<'EOF'
import sys, time
sys.path.insert(0, sys.argv[2])
from playout import scheduler as s
h = s.History(sys.argv[1]); e = s.Episode(id="e1", title="t", file="e1.mp4", duration_s=3600)
h.record(s.Pick(e, 1, "normal"), started_at=time.time() + 86400, picked_at=time.time() + 86400); h.close()
EOF
newest() { python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('SELECT MAX(picked_at) FROM plays').fetchone()[0])" "$T/s/state/history.db"; }
B=$(newest)
PATH="$T/bin:$PATH" python3 "$ROOT/playout/scheduler.py" --config "$T/s/config.yaml" fix-clock --apply > "$T/o" 2>&1
echo "unsynchronized, --apply: exit $? ; changed: $([ "$(newest)" = "$B" ] && echo no || echo yes) ; $(tail -1 "$T/o" | cut -c1-120)"
PATH="$T/bin:$PATH" python3 "$ROOT/playout/scheduler.py" --config "$T/s/config.yaml" fix-clock --apply --clock-is-right > "$T/o" 2>&1
echo "unsynchronized, --apply --clock-is-right: exit $? ; changed: $([ "$(newest)" = "$B" ] && echo no || echo yes) ; $(tail -1 "$T/o")"

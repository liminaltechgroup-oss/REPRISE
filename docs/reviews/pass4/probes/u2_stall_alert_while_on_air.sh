#!/bin/bash
# Probe (3b): the new never-airing alert (STALLED_PICKS) against a station that IS on air.
# The engine fetches the next episode the moment the current one starts. If the first few picks for that
# slot are damaged files (readable, so the scheduler offers them; the engine cannot decode them), it
# retries every 10 s until a good one is queued. Four damaged picks in a row plus the good one waiting
# make 5 picks "since the last on-air report", the oldest made right at the start of the episode on air.
# Real engine (writing to a file), real scheduler, real watchdog --once.
# Station: two good 240 s episodes (G1, G2), and four damaged files D1 to D4 that join the catalog while
# the first episode is on air (the cooldown and the count rule then make all four come up in a row).
# STALL_GRACE_S=30 because these episodes are 4 minutes long; with the default 300 s the same happens
# 5 minutes into any episode longer than about 6 minutes.
# Container playout-review, removed at the end. Temporary files under docs/reviews/pass4/scratch/.
# Run from the repo root: bash docs/reviews/pass4/probes/u2_stall_alert_while_on_air.sh   (about 6 minutes)
set -u
ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
mkdir -p "$ROOT/docs/reviews/pass4/scratch" && T=$(mktemp -d -p "$ROOT/docs/reviews/pass4/scratch") || exit 1
cleanup() { docker rm -f playout-review >/dev/null 2>&1; rm -rf "$T"; }
trap cleanup EXIT
S="$T/station"
mkdir -p "$S/library" "$S/media" "$S/state" "$S/out"
cat > "$S/config.yaml" <<'EOF'
cooldown_hours: 0.1
topic_gap: 0
paths:
  catalog: catalog.yaml
  library_root: library
  history_db: state/history.db
EOF
ff() { ffmpeg -hide_banner -loglevel error -y "$@"; }
for n in 1 2; do
  ff -f lavfi -i "testsrc2=size=640x360:rate=30" -f lavfi -i "sine=frequency=$((300 + 200 * n)):sample_rate=48000" \
     -t 240 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -ac 2 "$S/library/g$n.mp4"
done
ff -f lavfi -i "color=c=gray:size=640x360:rate=30" -f lavfi -i "sine=frequency=200:sample_rate=48000" \
   -t 5 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -ac 2 "$S/media/standby.mp4"
for n in 1 2 3 4; do head -c 300000 /dev/urandom > "$S/library/d$n.mp4"; done
good() { printf -- "- id: g1\n  file: g1.mp4\n  duration_s: 240\n- id: g2\n  file: g2.mp4\n  duration_s: 240\n"; }
good > "$S/catalog.yaml"
printf "STREAM_URL=rtmp://127.0.0.1:1/live\nSTREAM_KEY=probe-key\nPLAYOUT_TEST_FILE=/station/out/stream.ts\n" > "$S/.env"
chmod 600 "$S/.env"
ENGINE_CONTAINER=playout-review bash "$ROOT/scripts/run.sh" "$S" > "$T/o" 2>&1
echo "run.sh: exit $? : $(tail -1 "$T/o")"
aired_count() { python3 -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('SELECT COUNT(aired_at) FROM plays').fetchone()[0])" "$S/state/history.db" 2>/dev/null || echo 0; }
for _ in $(seq 1 60); do [ "$(aired_count)" -ge 1 ] && break; sleep 2; done
echo "first episode on air; adding D1 to D4 to the catalog"
{ good; for n in 1 2 3 4; do printf -- "- id: d$n\n  file: d$n.mp4\n  duration_s: 240\n"; done; } > "$S/catalog.yaml"
for _ in $(seq 1 200); do [ "$(aired_count)" -ge 2 ] && break; sleep 2; done
echo "second episode on air; waiting 70 s (inside its 240 s)"
sleep 70
echo "history (seq, id, picked s after the 2nd airing, aired):"
python3 - "$S/state/history.db" <<'EOF'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
second = c.execute("SELECT aired_at FROM plays WHERE aired_at IS NOT NULL ORDER BY seq LIMIT 1 OFFSET 1").fetchone()[0]
for seq, eid, picked, aired in c.execute("SELECT seq, episode_id, picked_at, aired_at FROM plays ORDER BY seq"):
    print(f"    {seq:3d} {eid:3s} picked {picked - second:+7.1f} s  aired {'-' if aired is None else f'{aired - second:+7.1f} s'}")
EOF
echo "engine: running=$(docker container inspect -f '{{.State.Running}}' playout-review); last episode line: $(docker logs playout-review 2>&1 | grep 'scheduler: annotate' | tail -1 | sed 's/.*episode_id="\([^"]*\)".*/\1/')"
echo "what is on air now (the newest on-air report): $(python3 -c "import sqlite3,sys,time; r=sqlite3.connect(sys.argv[1]).execute('SELECT episode_id, aired_at FROM plays WHERE aired_at IS NOT NULL ORDER BY seq DESC LIMIT 1').fetchone(); print(r[0], 'since', round(time.time()-r[1]), 's, length 240 s')" "$S/state/history.db")"
STALL_GRACE_S=30 ENGINE_CONTAINER=playout-review python3 "$ROOT/playout/watchdog.py" --config "$S/config.yaml" --once > "$T/w" 2>&1
echo "watchdog --once: exit $?"; sed "s#$T#<tmp>#g" "$T/w" | sed 's/^/    /'

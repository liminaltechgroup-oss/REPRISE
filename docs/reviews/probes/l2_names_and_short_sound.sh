#!/bin/bash
# Live probe: (1) a library file with spaces and accented letters in its name, cataloged with
# "prep.py catalog"; (2) a prepared episode whose sound stops 8 s before its picture (prep accepts it,
# see p5_prep_edges.sh). Both get weight 1000 so they are picked. 90 s engine run to a file.
# Needs scripts/dev/make_demo.sh first. Container: playout-review. Run from the repo root.
set -u
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
[ -f "$ROOT/demo/catalog.yaml" ] || { echo "run scripts/dev/make_demo.sh first" >&2; exit 1; }
T=$(mktemp -d); ST="$T/station"
trap 'docker rm -f playout-review >/dev/null 2>&1; rm -rf "$T"' EXIT
cp -r "$ROOT/demo" "$ST"; rm -rf "$ST/state/"* "$ST/out/"* "$ST/masters"
printf "cooldown_hours: 0.01\ntopic_gap: 0\npaths:\n  library_root: library\n" > "$ST/config.yaml"
NAME="$(printf '\303\211pisode sp\303\251cial n\302\2602.mp4')"   # accented E, accented e, degree sign
cp "$ST/library/demo-episode-2.mp4" "$ST/library/$NAME"
python3 "$ROOT/playout/prep.py" --config "$ST/config.yaml" catalog | tail -1
ffmpeg -v error -y -f lavfi -i testsrc2=size=1280x720:rate=30:duration=14 -f lavfi -i sine=frequency=500:duration=6 \
  -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$T/shortsound.mp4"
python3 "$ROOT/playout/prep.py" --config "$ST/config.yaml" add "$T/shortsound.mp4" --id shortsound
python3 - "$ST/catalog.yaml" <<'EOF'
import sys, yaml
path = sys.argv[1]; entries = yaml.safe_load(open(path, encoding="utf-8"))
for e in entries:
    e["weight"] = 1000.0 if e["id"] == "shortsound" or e["file"].startswith("\u00c9pisode") else 1.0
yaml.safe_dump(entries, open(path, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
EOF
grep -A2 'id: pisode\|id: shortsound' "$ST/catalog.yaml" | grep -E 'id:|file:'
python3 "$ROOT/playout/scheduler.py" --config "$ST/config.yaml" check
docker rm -f playout-review >/dev/null 2>&1
timeout 90 docker run --rm --name playout-review --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$ROOT":/playout:ro -v "$ST":/station -e PLAYOUT_STATION=/station -e OVERLAY=1 \
  -e PLAYOUT_TEST_FILE=/station/out/test.flv playout > "$T/engine.log" 2>&1
DB="$ST/state/history.db"
echo "picked / reported on air, by episode:"
sqlite3 "$DB" "SELECT episode_id, COUNT(*), SUM(aired_at IS NOT NULL) FROM plays GROUP BY episode_id" 2>/dev/null \
  || python3 -c "import sqlite3,sys; [print(*r, sep='|') for r in sqlite3.connect(sys.argv[1]).execute('SELECT episode_id, COUNT(*), SUM(aired_at IS NOT NULL) FROM plays GROUP BY episode_id')]" "$DB"
echo "engine log: scheduler failures $(grep -c 'scheduler failed' "$T/engine.log"), aired report failures $(grep -c 'aired report failed' "$T/engine.log"), errors $(grep -iE 'exception|Runtime_error|severe|critical' "$T/engine.log" | grep -vc liq-cache)"
grep -iE 'severe|critical|exception' "$T/engine.log" | grep -v liq-cache | head -3 | cut -c1-200
OUT="$ST/out/test.flv"
echo "output: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" | cut -d. -f1) s, decode errors $(ffmpeg -v error -i "$OUT" -f null - 2>&1 | wc -l), silences over 0.3 s $(ffmpeg -v info -i "$OUT" -af silencedetect=noise=-50dB:d=0.3 -vn -f null - 2>&1 | grep -c silence_start)"
ffmpeg -v info -i "$OUT" -af silencedetect=noise=-50dB:d=0.3 -vn -f null - 2>&1 | grep -E 'silence_(start|end)' | head -6
echo "airings in order, seconds after the first, with the catalog duration (an episode's slot = next start - its start):"
python3 -c "
import sqlite3, sys
rows = sqlite3.connect(sys.argv[1]).execute('SELECT episode_id, aired_at, duration_s FROM plays WHERE aired_at IS NOT NULL ORDER BY aired_at').fetchall()
for (eid, at, dur), nxt in zip(rows, rows[1:] + [(None, None, None)]):
    slot = '' if nxt[1] is None else f'{nxt[1] - at:5.1f}'
    print(f'{at - rows[0][1]:6.1f}  slot {slot:>5}  catalog {dur:5.1f}  {eid}')
" "$DB"

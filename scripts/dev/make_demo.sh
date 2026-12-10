#!/bin/bash
# Build a throwaway demo station under demo/: synthetic masters -> prep -> library + catalog.
# Uses only generated test patterns. Safe to delete demo/ at any time.
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"
DEMO="$ROOT/demo"
rm -rf "$DEMO"
mkdir -p "$DEMO/masters" "$DEMO/library" "$DEMO/media/bumpers" "$DEMO/state" "$DEMO/out"

cat > "$DEMO/config.yaml" <<'EOF'
cooldown_hours: 0.02
topic_gap: 1
fresh_days: 30
fresh_boost: 1.5
paths:
  catalog: catalog.yaml
  library_root: library
  history_db: state/history.db
EOF

# Masters differ on purpose (size, frame rate, sample rate, loudness) to exercise prep.
patterns=("testsrc2=size=1280x720:rate=25" "smptebars=size=1920x1080:rate=30" "testsrc=size=1280x720:rate=24"
          "rgbtestsrc=size=854x480:rate=30" "yuvtestsrc=size=1920x1080:rate=60" "pal75bars=size=1280x720:rate=25"
          "smptehdbars=size=1920x1080:rate=30" "testsrc2=size=640x360:rate=15")
n=0
for pattern in "${patterns[@]}"; do
  n=$((n + 1))
  freq=$((220 + 110 * n))
  rate=$([ $((n % 2)) -eq 0 ] && echo 44100 || echo 48000)
  volume=$((-3 * n))
  ffmpeg -hide_banner -loglevel error -y -f lavfi -i "$pattern" \
    -f lavfi -i "sine=frequency=$freq:sample_rate=$rate" -af "volume=${volume}dB" -t 14 \
    -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac -ac 1 "$DEMO/masters/Demo Episode $n.mp4"
  python3 "$ROOT/playout/prep.py" --config "$DEMO/config.yaml" add "$DEMO/masters/Demo Episode $n.mp4" \
    --title "Demo Episode $n"
done

# The standby clip is a plain grey card with a low tone, so it cannot be mistaken for an episode.
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "color=c=gray:size=1280x720:rate=30" \
  -f lavfi -i "sine=frequency=150" -t 8 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$DEMO/masters/standby.mp4"
python3 "$ROOT/playout/prep.py" --config "$DEMO/config.yaml" standby "$DEMO/masters/standby.mp4"
# One short bumper, so every demo and proof run also exercises the bumper rotation.
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "color=c=navy:size=1280x720:rate=30" \
  -f lavfi -i "sine=frequency=900" -t 4 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$DEMO/masters/Station Ident.mp4"
python3 "$ROOT/playout/prep.py" --config "$DEMO/config.yaml" bumper "$DEMO/masters/Station Ident.mp4"

python3 - "$DEMO/catalog.yaml" <<'EOF'
import sys, yaml
path = sys.argv[1]
entries = yaml.safe_load(open(path))
for index, entry in enumerate(entries):
    entry["topics"] = ["even" if index % 2 == 0 else "odd"]
yaml.safe_dump(entries, open(path, "w"), sort_keys=False)
EOF

echo "--- uniformity of prepared files (one line per distinct format; expect exactly 1 line)"
for f in "$DEMO"/library/*.mp4 "$DEMO/media/standby.mp4"; do
  ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,sample_rate,channels \
    -of csv=p=0 "$f" | tr '\n' ' '; echo
done | sort | uniq -c
echo "--- loudness of each prepared episode (masters ranged from -3 dB to -24 dB; target -16 LUFS)"
for f in "$DEMO"/library/*.mp4; do
  ffmpeg -hide_banner -nostdin -i "$f" -af loudnorm=print_format=json -vn -f null - 2>&1 | grep input_i | tr -d ' ",' | cut -d: -f2
done | tr '\n' ' '; echo
echo "--- station check"
python3 "$ROOT/playout/scheduler.py" --config "$DEMO/config.yaml" check

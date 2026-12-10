#!/usr/bin/env python3
"""Probe (new mechanism c): how long 'scheduler.py next' takes on a large history.

EFFECTIVE_START runs a correlated subquery for every pick with no on-air report: it scans forward to
the next reported airing. Each 'next' evaluates it for the whole table twice (by id and by file).
The engine gives 'next' 30 seconds (process.run timeout=30. in playout.liq) and then plays standby.

Builds history files of 100,000 rows (11 years of one-hour episodes) in a station folder, then times
the real CLI 'next':
  A. one pick in 25 has no report (the author's W8 case)
  B. the newest N picks have no report (reports failing for a stretch), N = 2,000 / 5,000 / 10,000 / 20,000
  C. the old rule (b60c198 SQL) on case B with the largest N, for comparison
Run from the repo root: python3 docs/reviews/pass2/probes/q4_effective_start_speed.py
"""
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

ROWS, EPISODES = 100_000, 300
HOUR = 3600.0


def build(station: Path, unreported) -> Path:
    db = station / "state" / "history.db"
    if db.exists():
        db.unlink()
    h = s.History(db)
    now = time.time()
    start = now - ROWS * HOUR
    rows = []
    for seq in range(ROWS):
        t = start + seq * HOUR
        aired = None if unreported(seq) else t
        rows.append((f"e{seq % EPISODES:03d}", t, HOUR, 10, "normal", t, aired, 0, f"e{seq % EPISODES:03d}.mp4"))
    with h.locked():
        h.conn.executemany("INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at,"
                           " aired_at, dropped, file) VALUES (?,?,?,?,?,?,?,?,?)", rows)
    h.close()
    return db


def time_next(station: Path) -> str:
    began = time.monotonic()
    result = subprocess.run([sys.executable, str(ROOT / "playout/scheduler.py"), "--config",
                             str(station / "config.yaml"), "next", "--plain"],
                            capture_output=True, text=True, timeout=3600)
    took = time.monotonic() - began
    return f"{took:7.2f} s (exit {result.returncode})"


with tempfile.TemporaryDirectory() as folder:
    station = Path(folder)
    (station / "library").mkdir()
    (station / "media").mkdir()
    (station / "media" / "standby.mp4").write_bytes(b"")
    (station / "config.yaml").write_text("cooldown_hours: 96\ntopic_gap: 0\npaths:\n  library_root: library\n")
    (station / "catalog.yaml").write_text("".join(
        f"- id: e{n:03d}\n  file: e{n:03d}.mp4\n  duration_s: 3600\n" for n in range(EPISODES)))
    for n in range(EPISODES):
        (station / "library" / f"e{n:03d}.mp4").write_bytes(b"")
    build(station, lambda seq: False)
    print(f"0. {ROWS} rows, every pick reported:          next took {time_next(station)}")
    build(station, lambda seq: seq % 25 == 0)
    print(f"A. {ROWS} rows, 1 in 25 unreported:            next took {time_next(station)}")
    for tail in (2_000, 5_000, 10_000, 20_000):
        build(station, lambda seq, tail=tail: seq >= ROWS - tail)
        print(f"B. {ROWS} rows, newest {tail:6d} unreported:      next took {time_next(station)}")
    db = station / "state" / "history.db"
    conn = sqlite3.connect(db)
    began = time.monotonic()
    conn.execute("SELECT episode_id, MAX(COALESCE(aired_at, started_at)) FROM plays GROUP BY episode_id").fetchall()
    print(f"C. same file (newest 20000 unreported), old b60c198 query: {time.monotonic() - began:.2f} s")
    conn.close()

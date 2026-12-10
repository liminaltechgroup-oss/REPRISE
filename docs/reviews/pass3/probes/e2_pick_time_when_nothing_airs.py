#!/usr/bin/env python3
"""Probe (follow-up to e1): how long one pick takes once the history holds N picks and none of them
ever aired, which is what an engine that cannot read its files writes (one pick every ~10 s, e1).
The engine gives each 'next' 30 s (playout.liq process.run timeout=30.).

Real History and schedule_next on a history file on disk; 100 one-hour episodes, 96 h window.
Run from the repo root: python3 docs/reviews/pass3/probes/e2_pick_time_when_nothing_airs.py
"""
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=3600.0) for n in range(100)]
rules = s.Rules(cooldown_hours=96, topic_gap=0)
T0 = 1_800_000_000.0
with tempfile.TemporaryDirectory() as folder:
    history = s.History(Path(folder) / "history.db")
    made = 0
    for target in (2_000, 8_640, 17_280, 25_920):
        with history.locked():
            while made < target:
                e = episodes[made % 100]
                history.conn.execute(
                    "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, file)"
                    " VALUES (?, ?, ?, 1, 'normal', ?, ?)", (e.id, T0 + 10 * made, 3600.0, T0 + 10 * made, e.file))
                made += 1
        began = time.perf_counter()
        s.schedule_next(episodes, rules, history, T0 + 10 * made, random.Random(1))
        made += 1
        took = time.perf_counter() - began
        print(f"{target:6d} picks, none aired (about {target / 8640:.1f} days at one pick per 10 s): "
              f"one pick took {took:6.2f} s")
    history.close()

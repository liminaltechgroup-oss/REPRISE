#!/usr/bin/env python3
"""Probe (3e): History.latest_starts (one pass in Python) against the old EFFECTIVE_START SQL of dac4695.

Part 1: 3,000 random histories with every shape the scheduler can write: dropped picks, picks whose
report was lost, rows without a file (from before the file column), equal times, picks re-aired under
another id, on-air reports earlier than the planned start. Both answers must be identical.
Part 2: the time of one real pick (schedule_next) on 300,000 rows, normal and with a long unaired run.
Run from the repo root: python3 docs/reviews/pass4/probes/u1_latest_starts_equiv.py
"""
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

OLD = ("COALESCE(p.aired_at, MAX(p.started_at, COALESCE("
       "(SELECT n.aired_at FROM plays n WHERE n.seq > p.seq AND n.aired_at IS NOT NULL"
       " ORDER BY n.seq LIMIT 1),"
       " p.started_at)))")


def old_answers(history):
    by_id = dict(history.conn.execute(f"SELECT p.episode_id, MAX({OLD}) FROM plays p GROUP BY p.episode_id"))
    by_file = dict(history.conn.execute(
        f"SELECT p.file, MAX({OLD}) FROM plays p WHERE p.file IS NOT NULL GROUP BY p.file"))
    return by_id, by_file


def random_history(rng):
    history = s.History(":memory:")
    rows = []
    t = 1_800_000_000.0
    ids = [f"e{n}" for n in range(rng.randint(1, 8))]
    for _ in range(rng.randint(0, 60)):
        t += rng.choice([0.0, 0.0, 1.0, 10.0, 600.0])            # equal times on purpose
        eid = rng.choice(ids)
        file = rng.choice([None, f"{rng.choice(ids)}.mp4", f"{eid}.mp4"])
        started = t + rng.choice([0.0, 30.0, -5.0, 900.0])
        aired = rng.choice([None, None, t, t + rng.choice([0.0, 2.0, -50.0, 1200.0])])
        dropped = rng.choice([0, 0, 0, 1])
        rows.append((eid, started, 600.0, 1, "normal", t, aired, dropped, file))
    history.conn.executemany(
        "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, aired_at, dropped, file)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return history


def main():
    rng = random.Random(4)
    differ = 0
    for case in range(3000):
        history = random_history(rng)
        new = history.latest_starts()
        old = old_answers(history)
        if new != old:
            differ += 1
            if differ <= 3:
                print(f"case {case}: new {new} old {old}")
        history.close()
    print(f"part 1: 3000 random histories, answers that differ: {differ}")

    for label, aired_every in (("normal life (every pick aired)", 1), ("last 100,000 picks never aired", None)):
        history = s.History(":memory:")
        rows = []
        t0 = 1_800_000_000.0
        for n in range(300_000):
            t = t0 + 10.0 * n
            aired = t if (aired_every and True) or n < 200_000 else None
            if aired_every is None and n >= 200_000:
                aired = None
            rows.append((f"e{n % 400}", t, 2700.0, 1, "normal", t, aired, 0, f"e{n % 400}.mp4"))
        history.conn.executemany(
            "INSERT INTO plays (episode_id, started_at, duration_s, pool_size, reason, picked_at, aired_at, dropped, file)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        episodes = [s.Episode(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=2700.0) for n in range(400)]
        began = time.perf_counter()
        s.schedule_next(episodes, s.Rules(cooldown_hours=96), history, t0 + 10.0 * 300_000 + 5, random.Random(1))
        took = time.perf_counter() - began
        began = time.perf_counter()
        old_answers(history) if aired_every else None
        old_took = time.perf_counter() - began
        print(f"part 2: one pick on 300,000 rows, {label}: {took:.2f} s"
              + (f" (old SQL alone: {old_took:.2f} s)" if aired_every else ""))
        history.close()


if __name__ == "__main__":
    main()

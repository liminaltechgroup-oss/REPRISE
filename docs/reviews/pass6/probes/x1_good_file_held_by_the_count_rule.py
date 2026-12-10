#!/usr/bin/env python3
"""Probe X1: during a spell of failed picks, can the count rule (recent floor) hide every good file?

recent_floor() keeps the newest F picks (dropped = 0) from returning. Tries are not picks there, but
the first TRIES_AFTER_PICKS (5) failed picks of each spell are. So after a good episode airs and the
next 5 picks fail, the floor holds those 5 damaged files plus the good episode(s) aired just before.
If every playable file is inside the floor, no rule ever offers it again during the spell: the
fallback candidates and the second look both leave floor ids out, and tries never move the floor.

Engine model as in docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py: a damaged file costs 10 s
and the engine asks again; a good file airs at once, is reported, and plays its full length.

Run from the repo root with a code tree: `.` for HEAD, or docs/reviews/pass6/scratch/r4 (9867a29) or
docs/reviews/pass6/scratch/r3 (affe0cd), made with git archive.
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, good_count, window_h, length_s, hours_after, seed=1, warm_days=3):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:02d}", title="t", file=f"e{n:02d}.mp4", duration_s=length_s)
                for n in range(count)]
    good = {f"e{n:02d}" for n in range(count - good_count, count)}
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    while now < T0 + warm_days * 86400:            # normal days, every file plays
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        now += length_s
    start = now
    aired, handed = [], []
    last_air = now
    longest_gap = 0.0
    while now < start + hours_after * HOUR:         # from now on only the files in `good` play
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode.id)
        if pick.episode.id in good:
            longest_gap = max(longest_gap, now - last_air)
            history.mark_aired(pick.episode.id, now)
            aired.append(pick.episode.id)
            now += length_s
            last_air = now
        else:
            now += 10
    longest_gap = max(longest_gap, now - last_air)
    floor = s.recent_floor(episodes, rules)
    tail = handed[-100:]
    print(f"  {count} x {length_s / 60:.0f} min, {good_count} good, window {window_h} h, floor {floor}, seed {seed}: "
          f"in {hours_after} h {len(handed)} picks, {len(aired)} aired, longest time with nothing on air "
          f"{longest_gap / 3600:.2f} h; good files among the last 100 picks: {len(good & set(tail))}")
    history.close()
    return len(aired)


print(f"code: {CODE}")
print("case 1: 12 one-hour episodes, window 24 h (floor 6), 1 good file")
for seed in (1, 2, 3):
    run(12, 1, 24, 3600, 12, seed)
print("case 2: 24 one-hour episodes, window 24 h (floor 12), 2 good files")
for seed in (1, 2, 3):
    run(24, 2, 24, 3600, 12, seed)
print("case 3: 40 one-hour episodes, window 48 h (floor 20), 3 and 4 good files")
for good_count in (3, 4):
    run(40, good_count, 48, 3600, 12, 1)
print("case 4 (control): 12 one-hour episodes, window 24 h, 2 good files")
run(12, 2, 24, 3600, 12, 1)

#!/usr/bin/env python3
"""Probe X2: how many episodes air inside their window after a spell in which nothing played,
and how early, in the worst case rather than the average.

docs/AUDIT-0.3.md W17 and section 10 and the changed test say: at most one early airing, once every
rested episode has failed twice. Two things the test does not model:
  1. The real engine fetches the next episode at the same moment it reports the one going on air
     (request.dynamic prefetch, on_track synchronous=false). In the demo history 9 of 42 next picks
     were made before the aired report of the episode before them was recorded
     (docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py). Such a pick is still made in the spell.
  2. The spell can end at any moment of the fallback rotation, not only at its first step.

Library longer than its window in both cases; the disk fails (nothing plays) for `minutes`, then
everything plays again. After that, 5 normal days. Early = an airing less than the window after the
same episode's previous real airing.

Run from the repo root with a code tree: `.` for HEAD, docs/reviews/pass6/scratch/r4 for 9867a29.
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, window_h, minutes, prefetch_first, seed):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(count)]
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    truth, now = {}, T0
    for _ in range(int(window_h * 2.5)):
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        truth[pick.episode.id] = now
        now += HOUR
    for _ in range(minutes * 6):                    # nothing plays: a pick every 10 s
        s.schedule_next(episodes, rules, history, now, rng)
        now += 10
    early, worst = 0, None
    queued = None
    for step in range(120):
        if queued is None:
            pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        else:
            pick = queued
        if prefetch_first and step == 0:
            # The engine fetches the next episode before the report of this one is recorded.
            queued, _ = s.schedule_next(episodes, rules, history, now, rng)
        else:
            queued = None
        history.mark_aired(pick.episode.id, now)
        name = pick.episode.id
        if name in truth and now - truth[name] < window_h * HOUR - 1:
            early += 1
            gap = (now - truth[name]) / HOUR
            worst = gap if worst is None else min(worst, gap)
        truth[name] = now
        now += HOUR
        if queued is not None and step == 0:
            continue
    history.close()
    return early, worst


print(f"code: {CODE}")
for count, window_h in ((200, 96), (200, 150)):
    for prefetch_first in (False, True):
        most, shortest, at = 0, None, None
        for minutes in range(0, 121, 2):
            early, worst = run(count, window_h, minutes, prefetch_first, seed=minutes)
            if early > most:
                most = early
            if worst is not None and (shortest is None or worst < shortest):
                shortest, at = worst, minutes
        label = "next pick made before the report" if prefetch_first else "report first"
        print(f"  {count} x 60 min, window {window_h} h, spells of 0 to 120 min, {label}: most early airings "
              f"after one spell {most}; shortest gap {('%.1f h (spell %d min)' % (shortest, at)) if shortest else 'none'}")

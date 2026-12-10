#!/usr/bin/env python3
"""Probe: what one wrong wall-clock reading does to history.

The scheduler and the watchdog use time.time() for everything and store absolute times, so a
clock that is wrong for a while (a machine without a working battery-backed clock boots with a
stale date and syncs a minute later; a VM restored from a snapshot; a hand-set clock) leaves
rows that stay wrong. Against the real History and schedule_next: the clock is BEHIND by 30 days
for one pick (the engine starts at boot before time sync), then corrected; the episode that really
aired an hour earlier is treated as rested and airs again.
Run from the repo root: python3 docs/reviews/probes/p8_clock_jump.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T = 1_800_000_000.0
DAY = 86400.0
eps = [s.Episode(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600.0) for n in range(2)]
rules = s.Rules(cooldown_hours=96.0, topic_gap=0)

h = s.History(":memory:")
pick, _ = s.schedule_next(eps, rules, h, T - 30 * DAY, random.Random(1))     # boot, clock 30 days behind
first = pick.episode.id
h.mark_aired(first, T - 30 * DAY)
# Time sync a minute later. One hour on, the first episode has ended and the engine asks again.
pick2, _ = s.schedule_next(eps, rules, h, T + 60, random.Random(1)); h.mark_aired(pick2.episode.id, T + 60)
pick3, _ = s.schedule_next(eps, rules, h, T + 3660, random.Random(1))
print(f"clock behind 30 days at boot: aired {first}, then {pick2.episode.id}, then {pick3.episode.id} "
      f"({pick3.reason}) about 1 h after {first} really aired, inside a 96 h window")
h.close()

#!/usr/bin/env python3
"""Probe X2: after a long spell in which nothing plays, the fallback hands out one file every 10 s,
and when the files play again the same episode can air twice in a row.

Why: the first 5 failed picks of a spell are ordinary picks planned back to back (an hour apart for
one-hour episodes), so the last planned end moves about 5 hours ahead. Every later try is planned at
min(that end, now + 4 h); after about an hour, at that end exactly. latest_starts() counts a try at its
planned start, so once every candidate has been tried in that phase they all tie, and pick_next's
fallback (key: last start, then id) hands out the lowest id each time. That lasts until the clock passes
the planned end. The second look does not help: every rested episode has had its two offers.

The real engine asks for the next episode at the moment it reports the one going on air (request.dynamic
prefetch, on_track synchronous=false); in the demo history 9 of 42 next picks were made before the
report (docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py). If that happens for the first episode
after the spell, the second pick is made inside the spell and is the same file.

Run from the repo root: python3 docs/reviews/pass6/probes/x2_same_episode_twice_after_a_long_spell.py .
(or docs/reviews/pass6/scratch/r4 for 9867a29).
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, window_h, minutes, seed):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(count)]
    rules = s.Rules(cooldown_hours=window_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    for _ in range(int(window_h * 2.5)):            # normal days
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        now += HOUR
    handed = []
    for _ in range(minutes * 6):                    # nothing plays: a pick every 10 s
        pick, _ = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode.id)
        now += 10
    tail = handed[-60:]
    # The files play again. The engine takes the first pick and, before its on-air report is
    # recorded, fetches the next one.
    first, _ = s.schedule_next(episodes, rules, history, now, rng)
    second, _ = s.schedule_next(episodes, rules, history, now, rng)
    history.mark_aired(first.episode.id, now)
    history.mark_aired(second.episode.id, now + HOUR)
    report = history.rows(limit=2)
    history.close()
    return tail, first.episode.id, second.episode.id, report


print(f"code: {CODE}")
for count, window_h in ((200, 96), (300, 168)):
    for minutes in (40, 60, 80, 120, 180):
        tail, first, second, report = run(count, window_h, minutes, seed=minutes)
        same = "SAME EPISODE TWICE IN A ROW" if first == second else "different"
        print(f"  {count} x 60 min, window {window_h} h, spell {minutes:3d} min: last 60 picks of the spell name "
              f"{len(set(tail))} file(s); first two picks after it: {first}, {second} ({same})")

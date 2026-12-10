#!/usr/bin/env python3
"""Probe: "one episode back on air may be inside its window: one at most per spell (on a library longer
than its window)" (README never-airing row; AUDIT section 11; X2 row).

scripts/dev/spell_sweep.py checks this on 200/96 h, 300/168 h and 60/24 h: libraries about twice their
window, so dozens of episodes are rested by real airings when a spell starts. Here the same sweep (its own
end_here, copied) runs on libraries only a little longer than their window, where the spell's first five
ordinary failed picks (which rest a full window, they may have aired) use up the few rested episodes. Then
step 1 of _spell_pick has no rested episode to hand out after an early one, and with the engine's prefetch
the first two episodes back on air are both inside their window.

Run from the repo root with a code tree: `.` for HEAD, or docs/reviews/pass7/scratch/<commit>.
Prints, per library, the most early airings among the first two after the spell, over every end point.
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def end_here(history, episodes, rules, truth, now, fetch_first, seed):
    """Copied from scripts/dev/spell_sweep.py (HEAD), unchanged."""
    clone = s.History(":memory:")
    history.conn.backup(clone.conn)
    rng = random.Random(seed)
    window = rules.cooldown_hours * HOUR
    first, _ = s.schedule_next(episodes, rules, clone, now, rng)
    if fetch_first:
        second, _ = s.schedule_next(episodes, rules, clone, now, rng)
        clone.mark_aired(first.episode.id, now)
        clone.mark_aired(second.episode.id, now + first.episode.duration_s)
    else:
        clone.mark_aired(first.episode.id, now)
        second, _ = s.schedule_next(episodes, rules, clone, now + first.episode.duration_s, rng)
        clone.mark_aired(second.episode.id, now + first.episode.duration_s)
    clone.close()
    seen = dict(truth)
    early = 0
    for pick, when in ((first, now), (second, now + first.episode.duration_s)):
        name = pick.episode.id
        early += name in seen and when - seen[name] < window - 1
        seen[name] = when
    return early, first.episode.id == second.episode.id, (first.episode.id, second.episode.id)


def sweep(count, window_h, minutes, seed):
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
    worst = {False: (0, None, None), True: (0, None, None)}
    twice = {False: 0, True: 0}
    for n in range(minutes * 6 + 1):
        for fetch_first in (False, True):
            early, same, pair = end_here(history, episodes, rules, truth, now, fetch_first, seed * 100_000 + n)
            if early > worst[fetch_first][0]:
                worst[fetch_first] = (early, n, pair)
            twice[fetch_first] += same
        s.schedule_next(episodes, rules, history, now, rng)
        now += 10
    history.close()
    return worst, twice


print(f"code: {CODE}")
for count, window_h in ((12, 10), (24, 20), (100, 96), (100, 90), (60, 50)):
    floor = s.recent_floor([s.Episode(id="x", title="t", file="x", duration_s=HOUR)] * count,
                           s.Rules(cooldown_hours=window_h, topic_gap=0))
    for seed in (1, 2):
        worst, twice = sweep(count, window_h, 60, seed)
        def show(item):
            early, at, pair = item
            return f"{early}" + (f" (end point {at}: {pair[0]}, {pair[1]})" if at is not None else "")
        print(f"{count} x 60 min, window {window_h} h (longer than its window; floor {floor}), seed {seed}, "
              f"361 end points of a 60-minute spell: most early airings report first {show(worst[False])}, "
              f"fetch first {show(worst[True])}; same episode twice: {twice[False]}, {twice[True]}")

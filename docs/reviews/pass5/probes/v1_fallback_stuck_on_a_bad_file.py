#!/usr/bin/env python3
"""Probe V1: a library shorter than its window, some files damaged. Does the engine reach the good ones?

The U2 fix re-judges a fallback pick with tries left out (schedule_next, "settled"). In fallback mode
pick_next is deterministic: the longest-rested episode. Tries never change "settled", so once picks
become tries, every further pick is the same file. If that file is damaged and others are fine, the
engine is handed the damaged file every 10 s for ever and the standby clip carries the stream.

Real schedule_next, History and mark_aired with a simulated clock. Engine model: it asks for an
episode; a damaged file fails and it asks again 10 s later (retry_delay=10 in playout.liq); a good
file goes on air at once, is reported, and plays its full length. No prefetch (it does not change
which files are handed out while nothing plays).

Run from the repo root, once per code tree:
  python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py .                      (HEAD)
  python3 docs/reviews/pass5/probes/v1_fallback_stuck_on_a_bad_file.py docs/reviews/pass5/scratch/old (affe0cd)
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(count, bad_ids, cooldown_h, length_s, hours_after, seed=1):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:02d}", title="t", file=f"e{n:02d}.mp4", duration_s=length_s)
                for n in range(count)]
    rules = s.Rules(cooldown_hours=cooldown_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    while now < T0 + 2 * 86400:                     # two normal days
        pick, planned = s.schedule_next(episodes, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        now += length_s
    damaged_from = now
    handed, aired, standby_s = [], [], 0.0
    while now < damaged_from + hours_after * HOUR:   # from now on the files in bad_ids cannot be played
        pick, planned = s.schedule_next(episodes, rules, history, now, rng)
        handed.append(pick.episode.id)
        if pick.episode.id in bad_ids:
            standby_s += 10
            now += 10
        else:
            history.mark_aired(pick.episode.id, now)
            aired.append(pick.episode.id)
            now += length_s
    tail = handed[-50:]
    print(f"  library {count} x {length_s / 60:.0f} min, window {cooldown_h} h, damaged {len(bad_ids)}: "
          f"in {hours_after} h: {len(handed)} picks, {len(aired)} aired ({len(set(aired))} distinct), "
          f"standby {standby_s / 3600:.2f} h; last 50 picks name {len(set(tail))} file(s): {sorted(set(tail))[:4]}")
    history.close()


print(f"code: {CODE}")
print("case A: 12 episodes, 7 damaged, 5 good")
run(12, {f"e{n:02d}" for n in range(7)}, 24, 1800, 6)
for seed in (2, 3, 4):
    run(12, {f"e{n:02d}" for n in range(7)}, 24, 1800, 6, seed)
print("case B: 10 episodes, 9 damaged, 1 good")
run(10, {f"e{n:02d}" for n in range(9)}, 24, 1800, 6)
print("case D: 12 episodes, 8 or 9 damaged, 4 or 3 good, four seeds each")
for bad in (8, 9):
    for seed in (1, 2, 3, 4):
        run(12, {f"e{n:02d}" for n in range(bad)}, 24, 1800, 6, seed)


def new_batch(old_count, new_count, cooldown_h, length_s, hours_after, seed=1):
    """A small station airs normally; then a batch of new episodes is added and every new file is
    damaged (an incomplete copy, a codec the engine cannot decode). The old files stay good."""
    rng = random.Random(seed)
    old = [s.Episode(id=f"e{n:02d}", title="t", file=f"e{n:02d}.mp4", duration_s=length_s) for n in range(old_count)]
    new = [s.Episode(id=f"new{n:02d}", title="t", file=f"new{n:02d}.mp4", duration_s=length_s) for n in range(new_count)]
    rules = s.Rules(cooldown_hours=cooldown_h, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    while now < T0 + 2 * 86400:
        pick, planned = s.schedule_next(old, rules, history, now, rng)
        history.mark_aired(pick.episode.id, now)
        now += length_s
    added = now
    handed, aired, standby_s = [], [], 0.0
    while now < added + hours_after * HOUR:
        pick, planned = s.schedule_next(old + new, rules, history, now, rng)
        handed.append(pick.episode.id)
        if pick.episode.id.startswith("new"):
            standby_s += 10
            now += 10
        else:
            history.mark_aired(pick.episode.id, now)
            aired.append(pick.episode.id)
            now += length_s
    tail = handed[-50:]
    print(f"  {old_count} good + {new_count} new damaged, {length_s / 60:.0f} min, window {cooldown_h} h: "
          f"in {hours_after} h: {len(handed)} picks, {len(aired)} aired, standby {standby_s / 3600:.2f} h; "
          f"last 50 picks name {len(set(tail))} file(s): {sorted(set(tail))[:4]}")
    history.close()


print("case E: a small station adds a batch of new episodes whose files are all damaged")
for new_count in (5, 6, 8):
    new_batch(12, new_count, 24, 1800, 6)
new_batch(30, 6, 48, 3600, 6)
print("case C (control): 200 one-hour episodes, 190 damaged, window 96 h (library longer than its window)")
run(200, {f"e{n:02d}" for n in range(190)}, 96, 3600, 6)

#!/usr/bin/env python3
"""How many episodes air inside their window when a spell (nothing plays) ends, at every point it can end.

A station runs normally, then for `--minutes` nothing it is handed plays (the engine asks again every
10 s). At every one of those picks the history is copied and the spell is ended there: the next file
handed out plays. Two engine models:
  report first:   the first episode's on-air report is recorded before the engine asks for the next one.
  fetch first:    the engine fetches the next episode the moment the first starts, before its report
                  (what Liquidsoap's prefetch can do; in the demo history 9 of 42 next picks came first).
For each end point, the first two airings after the spell are checked: inside their window by real
airings ("early"), and whether they are the same episode. Prints the worst case over all end points.

Run from the repo root: python3 scripts/dev/spell_sweep.py [--minutes 180] [--seeds 3]
Takes a few minutes. Exit 0 when no end point gives more than one early airing or the same episode twice.
"""
import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def end_here(history, episodes, rules, truth, now, fetch_first, seed):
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
    return early, first.episode.id == second.episode.id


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
    worst = {False: 0, True: 0}
    twice = {False: 0, True: 0}
    for n in range(minutes * 6 + 1):
        for fetch_first in (False, True):
            early, same = end_here(history, episodes, rules, truth, now, fetch_first, seed * 100_000 + n)
            worst[fetch_first] = max(worst[fetch_first], early)
            twice[fetch_first] += same
        s.schedule_next(episodes, rules, history, now, rng)
        now += 10
    history.close()
    return worst, twice


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=int, default=180)
    parser.add_argument("--seeds", type=int, default=3)
    args = parser.parse_args()
    bad = False
    for count, window_h in ((200, 96), (300, 168), (60, 24)):
        for seed in range(1, args.seeds + 1):
            worst, twice = sweep(count, window_h, args.minutes, seed)
            ends = args.minutes * 6 + 1
            print(f"{count} x 60 min, window {window_h} h, seed {seed}, {ends} end points of a {args.minutes}-minute spell: "
                  f"most early airings report first {worst[False]}, fetch first {worst[True]}; "
                  f"same episode twice: {twice[False]}, {twice[True]}")
            bad |= max(worst.values()) > 1 or sum(twice.values()) > 0
    print("SPELL SWEEP:", "FAILED" if bad else "PASS")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

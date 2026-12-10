#!/usr/bin/env python3
"""Probe V2: can a pick that really AIRED be recorded as a try, so that it rests nothing?

retrying() calls a pick a try when 5 or more picks since the last on-air report came on average
closer together than 0.75 of the shortest of their lengths. With working reports a run never reaches
5. When on-air reports fail (the case the history is built to survive: "one of them may have aired
with its report lost"), the run grows by one per episode, and the spacing is the length of the
episodes that aired. One damaged file in the run (the engine skips it and asks again 10 s later)
pulls the average under 0.75 of the shortest while the run is short. The next pick, which goes on
air, is then recorded as a try. Once reports work again and anything is reported after it, that
airing rests nothing (latest_starts skips it), and the episode can come back inside the window.

Real schedule_next, History, mark_aired with a simulated clock. Library: 200 one-hour episodes,
cooldown 96 h, 10 of them damaged (5 percent). 10 normal days, then 12 h in which every on-air report
is lost (episodes air normally), then 6 normal days. Counts real airings that came back within 96 h
of the same file's previous real airing, over 20 seeds.

Run from the repo root, once per code tree:
  python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py .
  python3 docs/reviews/pass5/probes/v2_lost_reports_become_tries.py docs/reviews/pass5/scratch/old
"""
import random
import sys
from pathlib import Path

CODE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(CODE))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0
TRY = getattr(s, "TRY", None)


def run(seed, lost_hours=12):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(200)]
    damaged = {f"e{n:03d}" for n in range(0, 200, 20)}
    rules = s.Rules(cooldown_hours=96, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    real = []                                         # (time, id) of what truly went on air

    def step(report):
        nonlocal now
        pick, planned = s.schedule_next(episodes, rules, history, now, rng)
        if pick.episode.id in damaged:
            now += 10                                 # skipped; the engine asks again
            return
        now = max(now, planned) if report else now
        if report:
            history.mark_aired(pick.episode.id, now)
        real.append((now, pick.episode.id))
        now += HOUR

    while now < T0 + 10 * 86400:
        step(True)
    lost_from = now
    while now < lost_from + lost_hours * HOUR:
        step(False)
    back = now
    while now < back + 6 * 86400:
        step(True)
    aired_tries = 0
    if TRY is not None:
        aired_tries = sum(1 for (episode_id,) in history.conn.execute(
            "SELECT episode_id FROM plays WHERE dropped = ? AND picked_at >= ? AND picked_at < ?",
            (TRY, lost_from, back)) if episode_id not in damaged)
    last, repeats, shortest = {}, 0, None
    for when, episode_id in real:
        if episode_id in last and when - last[episode_id] < 96 * HOUR:
            repeats += 1
            gap = (when - last[episode_id]) / HOUR
            shortest = gap if shortest is None else min(shortest, gap)
        last[episode_id] = when
    history.close()
    return aired_tries, repeats, shortest


print(f"code: {CODE}")
total_tries = total_repeats = hit = 0
worst = None
for seed in range(20):
    tries, repeats, shortest = run(seed)
    total_tries += tries
    total_repeats += repeats
    hit += repeats > 0
    if shortest is not None:
        worst = shortest if worst is None else min(worst, shortest)
print(f"20 seeds: picks recorded as tries during the 12 h of lost reports that really aired: "
      f"{total_tries}; real airings back inside 96 h: {total_repeats} in {hit} seeds"
      + (f", shortest gap {worst:.1f} h" if worst is not None else ""))

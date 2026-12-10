#!/usr/bin/env python3
"""Probe (R10 follow-up): the clock guard only stops picks while the clock is behind the NEWEST
history entry. A clock that is behind real time but still after the newest entry passes the guard.

That is the ordinary shape of a boot with a dead clock battery after the machine was off for a while:
systemd sets the clock to no earlier than the moment it last saved it (shortly before shutdown), so at
boot the clock reads "just after the newest history entry", days behind real time, until time sync.
Docker restarts the engine at boot without waiting for time sync, so its first picks (the episode
and the prefetched next one) are stored days in the past. After sync they look rested.

Library: 200 one-hour episodes, 96 h window (recent floor 20). Normal airing up to T. Off for 5 days.
Boot: clock reads T + 60 s, real time is T + 5 days. Two picks are made and reported before sync.
Then the clock is right and the engine runs for 96 real hours. Counted: seeds in which one of the two
boot-time episodes airs again less than 96 real hours after its boot-time airing, and what the
scheduler's own report says about it.
Run from the repo root: python3 docs/reviews/pass2/probes/q1_clock_behind_but_after_history.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T = 1_800_000_000.0
HOUR, DAY = 3600.0, 86400.0
eps = [s.Episode(id=f"e{n:03d}", title="t", file=f"e{n:03d}.mp4", duration_s=HOUR) for n in range(200)]
rules = s.Rules(cooldown_hours=96.0, topic_gap=0)

breached_runs, guard_fired, report_saw = 0, 0, 0
SEEDS = 200
for seed in range(SEEDS):
    rng = random.Random(seed)
    h = s.History(":memory:")
    now = T - 200 * HOUR
    while now < T:                                   # normal life before the outage
        pick, _ = s.schedule_next(eps, rules, h, now, rng)
        h.mark_aired(pick.episode.id, now)
        now += HOUR
    real = T + 5 * DAY                               # machine was off five days
    wrong = T + 60                                   # clock at boot: last saved time
    boot = []
    try:
        for k in range(2):                           # the episode and the prefetched next one
            pick, _ = s.schedule_next(eps, rules, h, wrong + k * HOUR, rng)
            h.mark_aired(pick.episode.id, wrong + k * HOUR)
            boot.append((pick.episode.id, real + k * HOUR))
    except s.ConfigError:
        guard_fired += 1
        h.close()
        continue
    now = real + 2 * HOUR                            # clock synced; 96 real hours of normal running
    breach = False
    while now < real + 96 * HOUR:
        pick, _ = s.schedule_next(eps, rules, h, now, rng)
        h.mark_aired(pick.episode.id, now)
        for episode_id, really_aired in boot:
            if pick.episode.id == episode_id and now - really_aired < rules.cooldown_hours * HOUR:
                breach = True
        now += HOUR
    rows = h.rows(since=real, by_file=True)
    lookback = h.rows(since=real - 96 * HOUR, by_file=True)
    if s.report_numbers(rows, lookback, 96.0)["repeats"]:
        report_saw += 1
    breached_runs += breach
    h.close()
print(f"clock guard fired at boot: {guard_fired} of {SEEDS} runs")
print(f"a boot-time episode re-aired inside the 96 h window (real time): {breached_runs} of {SEEDS} runs")
print(f"runs where the scheduler's own report counted a repeat: {report_saw} of {SEEDS}")

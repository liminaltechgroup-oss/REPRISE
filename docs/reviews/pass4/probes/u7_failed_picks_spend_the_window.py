#!/usr/bin/env python3
"""Probe (fresh hunt, core promise): what a spell of failed picks does to the window AFTER it ends.

When the engine can open no file but the scheduler still offers them (files readable to the scheduler,
not playable by the engine: a disk returning read errors, every file damaged), the engine asks for an
episode every 10 s. Each failed pick is recorded and rests its file a full window from its PLANNED start,
which lies up to 4 hours in the future. The T2 fix added an alert for this state; it did not change the
history it leaves behind.

Real schedule_next, History, mark_aired and the report numbers, with a simulated clock. Library: 200
one-hour episodes, cooldown 96 h (the defaults the README suggests for this channel). Ten days of
normal airing, then N minutes in which every pick fails (one every 10 s), then five days of normal
airing again. Counts airings that really went on air within 96 h of the same file's previous real
airing. N = 0 is the baseline.
Run from the repo root: python3 docs/reviews/pass4/probes/u7_failed_picks_spend_the_window.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
HOUR = 3600.0


def run(stall_minutes, seed=1):
    rng = random.Random(seed)
    episodes = [s.Episode(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=HOUR) for n in range(200)]
    rules = s.Rules(cooldown_hours=96, topic_gap=0)
    history = s.History(":memory:")
    now = T0
    real_airings = []                       # (time, file) of what truly went on air

    def air_one():
        nonlocal now
        pick, planned = s.schedule_next(episodes, rules, history, now, rng)
        now = max(now, planned)
        history.mark_aired(pick.episode.id, now)
        real_airings.append((now, pick.episode.file, pick.reason))
        now += HOUR

    while now < T0 + 10 * 86400:
        air_one()
    stall_end = now + stall_minutes * 60
    failed = 0
    while now < stall_end:
        s.schedule_next(episodes, rules, history, now, rng)   # the engine cannot open it; no report
        failed += 1
        now += 10
    recovered_at = now
    while now < recovered_at + 5 * 86400:
        air_one()
    last = {}
    repeats_after = 0
    fallback_after = 0
    shortest = None
    for when, file, reason in real_airings:
        if file in last and when - last[file] < 96 * HOUR and when >= recovered_at:
            repeats_after += 1
            gap = (when - last[file]) / HOUR
            shortest = gap if shortest is None else min(shortest, gap)
        if when >= recovered_at and reason != s.REASON_NORMAL:
            fallback_after += 1
        last[file] = when
    since = recovered_at + 4 * 86400
    report = s.report_numbers(history.rows(since=since, by_file=True),
                              history.rows(since=since - 96 * HOUR, by_file=True), 96,
                              history.dropped_count(since), history.unreported_count(since))
    print(f"failed picks for {stall_minutes:3d} min ({failed:4d} picks): in the 5 days after, "
          f"{repeats_after:3d} airings came back inside 96 h"
          + (f" (shortest gap {shortest:.1f} h)" if shortest is not None else "")
          + f", {fallback_after} fallback picks; daily report on day 5 after: {report['repeats']} repeats")
    history.close()


for minutes in (0, 10, 20, 30, 60):
    run(minutes)

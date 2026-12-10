#!/usr/bin/env python3
"""Probe (3d): the daily report line on a day when the engine asked every 10 s and nothing aired
(every file damaged), and on a normal day, through the real scheduler and report commands.
Library: 40 one-hour episodes, cooldown 24 h. The clock is simulated; the report is the real cmd_report
code (report_numbers on History.rows, dropped_count, unreported_count). Also: what airing_stall and
unreported_count say just after a restart that dropped the waiting picks, when something had aired before.
Run from the repo root: python3 docs/reviews/pass4/probes/u10_report_during_stall.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from playout import scheduler as s  # noqa: E402

T0 = 1_800_000_000.0
episodes = [s.Episode(id=f"e{n}", title="t", file=f"e{n}.mp4", duration_s=3600.0) for n in range(40)]
rules = s.Rules(cooldown_hours=24, topic_gap=0)


def report(history, now):
    since = now - 86400
    n = s.report_numbers(history.rows(since=since, by_file=True), history.rows(since=since - 86400, by_file=True),
                         24, history.dropped_count(since), history.unreported_count(since))
    return (f"last 24 h: {n['episodes']} episodes, {n['hours']:.1f} h scheduled, {n['distinct']} distinct, "
            f"{n['fallbacks']} fallback picks, {n['dropped']} fetched but never aired, {n['unreported']} picked "
            f"with no on-air report, {n['repeats']} repeats inside the 24 h window")


rng = random.Random(2)
h = s.History(":memory:")
now = T0
while now < T0 + 86400:                      # a normal day
    pick, planned = s.schedule_next(episodes, rules, h, now, rng)
    now = max(now, planned)
    h.mark_aired(pick.episode.id, now)
    now += 3600
print("normal day:      ", report(h, now))
end = now + 86400
while now < end:                             # a day of failed picks, one every 10 s
    s.schedule_next(episodes, rules, h, now, rng)
    now += 10
print("day of failures: ", report(h, now), "| airing_stall count:", h.airing_stall()[0])
h.drop_unaired(now)
print("after an engine restart (engine-start): airing_stall", h.airing_stall()[0], "| unreported_count", h.unreported_count(now - 86400))

#!/usr/bin/env python3
"""Which came first at each episode change in a real engine run: the aired report or the next pick?

The engine (liquidsoap/playout.liq) reports an airing in an asynchronous on_track handler and its
request.dynamic fetches the next episode at about the same moment. schedule_next plans the next start
from the last pick: aired_at + duration if the aired report was already recorded, else started_at +
duration. So the planned start of pick n+1 shows which of the two took the history lock first.

Usage: python3 docs/reviews/pass6/probes/x_prefetch_order_in_real_history.py demo/state/history.db
"""
import sqlite3
import sys

conn = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = conn.execute("SELECT seq, started_at, duration_s, aired_at FROM plays ORDER BY seq").fetchall()
before = after = unclear = 0
for (seq, started, dur, aired), (seq2, started2, _d2, _a2) in zip(rows, rows[1:]):
    if aired is None:
        continue
    via_report = aired + dur
    via_plan = started + dur
    if abs(via_report - via_plan) < 1e-3:
        unclear += 1
    elif abs(started2 - via_report) < 1e-3 or started2 < via_plan - 1e-3 and started2 >= via_report - 1e-3:
        after += 1
    elif abs(started2 - via_plan) < 1e-3:
        before += 1
        print(f"  pick {seq2} was made BEFORE the aired report of pick {seq} was recorded")
    else:
        unclear += 1
print(f"episode changes: next pick after the report {after}, before the report {before}, cannot tell {unclear}")

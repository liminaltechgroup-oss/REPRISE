#!/usr/bin/env python3
"""Print facts about a demo run for the proof scripts: history counts and engine-log counts.

Usage: station_facts.py STATION_DIR [ENGINE_LOG]
Output: one "name=value" per line.
"""
import sqlite3
import sys
from pathlib import Path

station = Path(sys.argv[1])
db = station / "state" / "history.db"
if db.exists():
    conn = sqlite3.connect(db)
    one = lambda query: conn.execute(query).fetchone()[0]
    print(f"picks={one('SELECT COUNT(*) FROM plays')}")
    print(f"aired={one('SELECT COUNT(*) FROM plays WHERE aired_at IS NOT NULL')}")
    print(f"dropped={one('SELECT COUNT(*) FROM plays WHERE dropped = 1')}")
    print(f"waiting={one('SELECT COUNT(*) FROM plays WHERE aired_at IS NULL AND dropped = 0')}")
    conn.close()
else:
    print("picks=0\naired=0\ndropped=0\nwaiting=0")
if len(sys.argv) > 2 and Path(sys.argv[2]).exists():
    log = Path(sys.argv[2]).read_text(encoding="utf-8", errors="replace")
    print(f"standby_switches={log.count('Switch to standby')}")
    print(f"scheduler_failures={log.count('scheduler failed')}")
    print(f"aired_report_failures={log.count('aired report failed')}")
    print(f"last_good_uses={log.count('last good copy')}")

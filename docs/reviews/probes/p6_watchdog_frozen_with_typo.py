#!/usr/bin/env python3
"""Probe: a catalog typo that nobody fixes turns off hang recovery.

A broken catalog is designed to be harmless: episodes keep airing from the last good copy,
and the watchdog alerts once an hour. While that problem is outstanding, Watch.step turns
every RESTART into CONFIG on the theory that the standby clip is carrying the stream. If the
engine then really freezes (docker pause in scripts/dev/live_run.sh is the same fault), it is
never restarted and no DOWN alert is sent; the only message is the hourly typo reminder,
which still says the same thing it said while the stream was fine.

Run from the repo root: python3 docs/reviews/probes/p6_watchdog_frozen_with_typo.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from playout import watchdog as w  # noqa: E402

T0 = 1_800_000_000.0
docker_calls, alerts, actions = [], [], []
frozen_at = T0 + 3600                      # the typo is already there; one hour later the engine freezes
watch = w.Watch(grace_s=300, container_state=lambda: (True, T0 - 86400),
                run_docker=lambda action: (docker_calls.append(action), (0, ""))[1],
                station_problem=lambda: "invalid YAML in /station/catalog.yaml: ...",
                heartbeat=lambda: frozen_at + 2700,     # last sign of life + one 45 min episode
                alert=alerts.append, log=lambda m: None)
for minute in range(12 * 60):
    actions.append(watch.step(T0 + 60 * minute))
print(f"12 h with a catalog typo, engine frozen after hour 1: restarts {len(docker_calls)}, "
      f"DOWN alerts {sum('DOWN' in a for a in alerts)}, typo reminders {len(alerts)}, "
      f"checks answered CONFIG {actions.count(w.CONFIG)}")
